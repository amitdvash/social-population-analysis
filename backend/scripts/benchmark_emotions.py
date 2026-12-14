# /// script
# requires-python = "==3.12.*"
# dependencies = [
#     "huggingface-hub==2.7.0",
#     "numpy==2.5.5",
#     "onnxruntime==1.32.0",
#     "psutil==7.2.2",
#     "tokenizers==0.23.3",
#     "torch==2.15.0",
#     "transformers==5.27.0",
# ]
#
# [tool.uv.sources]
# torch = { index = "pytorch-cpu" }
#
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# ///
"""CPU benchmark of the emotions module's two models (#120, docs/adr/emotions-module.md).

It runs outside the backend's environment, so it does not touch pyproject.toml or uv.lock.
Set HF_HOME to a cache outside the repo, then from the repo root:

    uv run --script backend/scripts/benchmark_emotions.py download
    uv run --script backend/scripts/benchmark_emotions.py check --threads 6
    uv run --script backend/scripts/benchmark_emotions.py sweep --threads 6 --out results.jsonl

Every text these commands score is synthetic and defined below. `review` scores a local CSV
for a manual read; run it on lab posts only with approval, and keep its input and output
out of the repo.
"""

import argparse
import hashlib
import itertools
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
import psutil

START = time.perf_counter()


@dataclass(frozen=True)
class ModelSpec:
    repo: str
    revision: str
    labels: tuple[str, ...]
    activation: str  # "softmax" (one class) or "sigmoid" (independent labels)
    max_length: int  # the length it was trained on, per its model card


SENTIMENT = ModelSpec(
    repo="Horizon-Labs/multilingual-sentiment-base",
    revision="527798bdff86b0e3edf1df2a61361879ca41e7ec",
    labels=("negative", "neutral", "positive"),
    activation="softmax",
    max_length=512,
)
EMOTIONS = ModelSpec(
    repo="Horizon-Labs/multilingual-emotions-base",
    revision="e45e74a580a979d0be0fa6e2576da93e3ce759d2",
    labels=(
        "admiration",
        "amusement",
        "anger",
        "annoyance",
        "approval",
        "caring",
        "confusion",
        "curiosity",
        "desire",
        "disappointment",
        "disapproval",
        "disgust",
        "embarrassment",
        "excitement",
        "fear",
        "gratitude",
        "grief",
        "joy",
        "love",
        "nervousness",
        "optimism",
        "pride",
        "realization",
        "relief",
        "remorse",
        "sadness",
        "surprise",
        "neutral",
    ),
    activation="sigmoid",
    max_length=256,
)
MODELS = {"sentiment": SENTIMENT, "emotions": EMOTIONS}
RUNTIMES = ("torch", "onnx", "onnx-int8")
ONNX_FILES = {"onnx": "onnx/model.onnx", "onnx-int8": "onnx/model_quantized.onnx"}
FILES = [
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "SHA256SUMS",
    "model.safetensors",
    *ONNX_FILES.values(),
]
EMOTIONS_ONLY_FILES = ["thresholds.json", "ekman_mapping.json"]

# Synthetic posts in the style of X: Hebrew, English and mixed, with links, mentions,
# hashtags, emoji, sarcasm and near-empty texts.
POSTS = [
    "Just got the job offer!!! 🎉🎉 Can't stop smiling",
    "Another Monday, another broken train. Great start to the week 🙄",
    "I'm so sorry for your loss. Thinking of you and your family.",
    "Does anyone know when the registration closes?",
    "This is absolutely disgusting. How is this allowed?",
    "Honestly scared about what happens next with the layoffs",
    "Thank you @user_a for the amazing talk today https://t.co/abc123 #grateful",
    "lol this thread is gold 😂😂",
    "The meeting is on Tuesday at 10.",
    "Wow. Did NOT see that coming.",
    "קיבלתי היום את התוצאות של הבדיקה והכול תקין, איזו הקלה 🙏",
    "עוד פקק של שעה בכביש 1. פשוט מושלם 🙄",
    "אני כל כך גאה בבת שלי, היא סיימה את התואר בהצטיינות!",
    "מישהו יודע מתי נפתחת ההרשמה לקורס?",
    "זה מגעיל ומביש. איך אף אחד לא עוצר את זה?",
    "מפחד ממה שיקרה מחר אחרי הפיטורים",
    "תודה רבה @user_b על ההרצאה המעולה https://example.com/talk #תודה",
    "חחחח אני לא מאמין שזה באמת קרה 😂",
    "הישיבה נדחתה ליום שלישי בשעה עשר.",
    "וואו, לא ציפיתי לזה בכלל!",
    "השירות היה מעולה אבל המחיר מטורף",
    "Finally finished the thesis!!! אין עליי 💪",
    "מרגיש קצת lost עם כל ה-deadlines השבוע 😩",
    "RIP to my phone, נפל לים 😭",
    "Great, just great. Another 'update' that breaks everything. תודה באמת.",
    "#חדשות #breaking",
    "🙂",
    "???",
    "@user_a @user_b @user_c",
    "https://t.co/xyz",
]
FILLER = {
    "en": "The committee met again this morning to review the schedule, the budget lines "
    "and the list of open items from the previous meeting. ",
    "he": "הוועדה התכנסה שוב הבוקר כדי לעבור על לוח הזמנים, על סעיפי התקציב ועל רשימת "
    "הנושאים הפתוחים מהישיבה הקודמת. ",
}
ENDING = {
    "en": "And after all of that, they cancelled it. I am furious and heartbroken.",
    "he": "ואחרי כל זה, הם ביטלו את הכול. אני כועס ושבור לב.",
}


# A link runs over the characters a URL may hold, so an emoji ends it, and it ends in a letter,
# a digit or one of /=&#%+-, so punctuation that closes the sentence is not part of it.
URL = re.compile(
    r"(?:https?://|(?<!\w)www\.)\w(?:[\w\-.~:/?#\[\]@!$&'()*+,;=%]*[\w/=&#%+-])?", re.IGNORECASE
)
# Names on X hold only these characters, so a Hebrew word touching one is kept. Before the @,
# they rule out a mention (an email address).
MENTION = re.compile(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_]+")

# The examples in docs/adr/emotions-module.md, decision 5. `check` fails if one is not met.
PREPROCESSING_EXAMPLES = {
    "so angry https://t.co/abc😡😡": "so angry http😡😡",
    "(see https://t.co/abc), wow!": "(see http), wow!",
    "really? https://t.co/abc?!": "really? http?!",
    "HTTPS://T.CO/ABC and WWW.Example.com": "http and http",
    "https://example.com/a?q=1&b=2#top": "http",
    "https://he.wikipedia.org/wiki/שלום": "http",
    "t.co/abc and example.com": "t.co/abc and example.com",
    "Awww...so cute": "Awww...so cute",
    "thanks @user_a!": "thanks @user!",
    "תודה ל@user_b": "תודה ל@user",
    "@user_aאיזה יופי": "@userאיזה יופי",
    "mail me@example.com": "mail me@example.com",
    "SO happy!!! 🎉 #grateful": "SO happy!!! 🎉 #grateful",
}


def preprocess(text: str) -> str:
    """Links and mentions become one placeholder each; emoji, hashtags and the rest stay."""
    return MENTION.sub("@user", URL.sub("http", text))


def check_preprocessing() -> None:
    for text, expected in PREPROCESSING_EXAMPLES.items():
        if preprocess(text) != expected:
            raise SystemExit(f"preprocess({text!r}) gave {preprocess(text)!r}, not {expected!r}")


def long_post(language: str, repeats: int) -> str:
    """A neutral text with the emotion only at its end, which truncation can cut off."""
    return FILLER[language] * repeats + ENDING[language]


def peak_rss_mb() -> float:
    if sys.platform == "win32":
        return float(psutil.Process().memory_info().peak_wset) / 2**20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # KiB on Linux


def rss_mb() -> float:
    return float(psutil.Process().memory_info().rss) / 2**20


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def model_dir(spec: ModelSpec, *, offline: bool = True) -> Path:
    from huggingface_hub import snapshot_download

    patterns = FILES + (EMOTIONS_ONLY_FILES if spec is EMOTIONS else [])
    return Path(
        snapshot_download(
            spec.repo, revision=spec.revision, allow_patterns=patterns, local_files_only=offline
        )
    )


def download(_: argparse.Namespace) -> None:
    for name, spec in MODELS.items():
        path = model_dir(spec, offline=False)
        print(f"## {name} {spec.repo}@{spec.revision}\n")
        for line in (path / "SHA256SUMS").read_text().splitlines():
            expected, file_name = line.split(maxsplit=1)
            file = path / file_name
            if not file.exists():
                if file_name in FILES + EMOTIONS_ONLY_FILES:
                    raise SystemExit(f"{spec.repo}: {file_name} was not downloaded")
                continue
            actual = sha256(file)
            print(f"- {file_name}: {file.stat().st_size / 1e6:,.1f} MB, sha256 {actual[:12]}")
            if actual != expected:
                raise SystemExit(f"SHA256 mismatch for {spec.repo} {file_name}")
        print()


class Scorer:
    """One model with its own tokenizer, one runtime, and the activation from its card.

    torch goes through transformers. The ONNX runtimes use only `tokenizers` and
    onnxruntime, as a deployment without torch and transformers would.
    """

    def __init__(self, spec: ModelSpec, runtime: str, threads: int, max_length: int) -> None:
        path = model_dir(spec)
        config = json.loads((path / "config.json").read_text())
        labels = tuple(config["id2label"][str(i)] for i in range(len(config["id2label"])))
        if labels != spec.labels:
            raise SystemExit(f"{spec.repo}: labels {labels} differ from {spec.labels}")
        self.spec = spec
        self.runtime = runtime
        self.max_length = max_length
        self.pad_id = int(config["pad_token_id"])
        if runtime == "torch":
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            torch.set_num_threads(threads)
            self.tokenizer = AutoTokenizer.from_pretrained(path)
            self.model = AutoModelForSequenceClassification.from_pretrained(
                path, dtype=torch.float32
            ).eval()
        else:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            self.fast_tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
            options = ort.SessionOptions()
            options.intra_op_num_threads = threads
            options.inter_op_num_threads = 1
            self.session = ort.InferenceSession(
                str(path / ONNX_FILES[runtime]), options, providers=["CPUExecutionProvider"]
            )

    def tokenize(self, texts: list[str], max_length: int | None = None) -> list[list[int]]:
        max_length = max_length or self.max_length
        if self.runtime == "torch":
            encoded = self.tokenizer(texts, truncation=True, max_length=max_length)
            return list(encoded["input_ids"])
        self.fast_tokenizer.no_padding()
        self.fast_tokenizer.enable_truncation(max_length)
        return [e.ids for e in self.fast_tokenizer.encode_batch(texts)]

    def logits(self, ids: list[list[int]]) -> np.ndarray:
        width = max(len(x) for x in ids)
        input_ids = np.full((len(ids), width), self.pad_id, dtype=np.int64)
        attention_mask = np.zeros((len(ids), width), dtype=np.int64)
        for row, tokens in enumerate(ids):
            input_ids[row, : len(tokens)] = tokens
            attention_mask[row, : len(tokens)] = 1
        if self.runtime == "torch":
            import torch

            with torch.inference_mode():
                output = self.model(
                    input_ids=torch.from_numpy(input_ids),
                    attention_mask=torch.from_numpy(attention_mask),
                )
            return output.logits.numpy()
        feeds = {"input_ids": input_ids, "attention_mask": attention_mask}
        return np.asarray(self.session.run(["logits"], feeds)[0])

    def probabilities(self, logits: np.ndarray) -> np.ndarray:
        x = logits.astype(np.float64)
        if self.spec.activation == "sigmoid":
            return (1 / (1 + np.exp(-x))).astype(np.float32)
        exp = np.exp(x - x.max(axis=1, keepdims=True))
        return (exp / exp.sum(axis=1, keepdims=True)).astype(np.float32)

    def score(
        self,
        texts: list[str],
        micro_batch: int,
        *,
        sort_by_length: bool = True,
        timings: dict[str, float] | None = None,
    ) -> np.ndarray:
        """Scores in the order of `texts`, in micro-batches of `micro_batch` posts."""
        started = time.perf_counter()
        ids = self.tokenize(texts)
        tokenized = time.perf_counter()
        order = list(range(len(ids)))
        if sort_by_length:
            order.sort(key=lambda i: len(ids[i]))
        scores = np.empty((len(ids), len(self.spec.labels)), dtype=np.float32)
        for start in range(0, len(order), micro_batch):
            chunk = order[start : start + micro_batch]
            scores[chunk] = self.probabilities(self.logits([ids[i] for i in chunk]))
        if timings is not None:
            timings["tokenize_s"] = timings.get("tokenize_s", 0) + tokenized - started
            timings["infer_s"] = timings.get("infer_s", 0) + time.perf_counter() - tokenized
            timings["tokens"] = timings.get("tokens", 0) + sum(len(x) for x in ids)
        return scores


def workload(mix: str, posts: int) -> list[str]:
    if mix == "posts":
        source = POSTS
    elif mix == "full":
        # About 90 tokens, the length of a post near X's 280-character limit.
        source = [" ".join(POSTS[i : i + 6]) for i in range(0, len(POSTS), 6)]
    elif mix == "long":
        # Each is longer than 512 tokens in both languages, so every post is truncated.
        source = [long_post("he", 20), long_post("en", 20)]
    else:
        raise SystemExit(f"unknown mix {mix}")
    return list(itertools.islice(itertools.cycle(source), posts))


def measure(args: argparse.Namespace) -> None:
    """One configuration in this process: cold start, then warm pipeline batches."""
    import_started = time.perf_counter()
    if args.runtime == "torch":
        import torch  # noqa: F401
        import transformers  # noqa: F401
    else:
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
    result: dict[str, Any] = {
        "runtime": args.runtime,
        "models": args.models,
        "threads": args.threads,
        "micro_batch": args.micro_batch,
        "mix": args.mix,
        "posts": args.posts,
        "import_s": time.perf_counter() - import_started,
    }
    scorers = []
    for name in args.models.split(","):
        spec = MODELS[name]
        load_started = time.perf_counter()
        scorers.append(Scorer(spec, args.runtime, args.threads, spec.max_length))
        result[f"load_{name}_s"] = time.perf_counter() - load_started
    result["rss_after_load_mb"] = rss_mb()
    result["peak_rss_load_mb"] = peak_rss_mb()

    texts = workload(args.mix, args.posts)
    for scorer in scorers:
        scorer.score(texts, args.micro_batch)
    result["cold_first_batch_s"] = time.perf_counter() - START

    durations = []
    timings: dict[str, float] = {}
    for _ in range(args.repeats):
        started = time.perf_counter()
        for scorer in scorers:
            scorer.score(texts, args.micro_batch, timings=timings)
        durations.append(time.perf_counter() - started)
    warm = statistics.median(durations)
    result.update(
        warm_batch_s=warm,
        warm_batch_max_s=max(durations),
        posts_per_s=args.posts / warm,
        tokenize_share=timings["tokenize_s"] / sum(durations),
        tokens_per_post=timings["tokens"] / (args.repeats * args.posts * len(scorers)),
        peak_rss_mb=peak_rss_mb(),
    )
    print(json.dumps(result))


def sweep(args: argparse.Namespace) -> None:
    """Runs `measure` in a fresh process per configuration, so memory and cold start are clean."""
    env = {**os.environ, "OMP_NUM_THREADS": str(args.threads), "HF_HUB_OFFLINE": "1"}
    rows = []
    for runtime, models, micro_batch, mix in itertools.product(
        args.runtimes.split(","), args.models.split(";"), args.micro_batches, args.mixes.split(",")
    ):
        command = [
            sys.executable,
            __file__,
            "measure",
            "--runtime",
            runtime,
            "--models",
            models,
            "--threads",
            str(args.threads),
            "--micro-batch",
            str(micro_batch),
            "--mix",
            mix,
            "--posts",
            str(args.posts),
            "--repeats",
            str(args.repeats),
        ]
        started = time.perf_counter()
        output = subprocess.run(command, env=env, capture_output=True, text=True)
        if output.returncode != 0:
            raise SystemExit(f"{' '.join(command[2:])} failed:\n{output.stderr}")
        row = json.loads(output.stdout.strip().splitlines()[-1])
        row["process_wall_s"] = time.perf_counter() - started
        rows.append(row)
        print(json.dumps(row), file=sys.stderr)
        if args.out:
            with open(args.out, "a", encoding="utf-8") as file:
                file.write(json.dumps(row) + "\n")
    print(environment())
    print(
        "| runtime | models | micro-batch | mix | load s | cold first batch s | warm batch s "
        "| posts/s | tokens/post | tokenize % | RSS after load MB | peak RSS MB |"
    )
    print("|" + "---|" * 12)
    for r in rows:
        load = sum(v for k, v in r.items() if k.startswith("load_"))
        print(
            f"| {r['runtime']} | {r['models']} | {r['micro_batch']} | {r['mix']} | {load:.1f} "
            f"| {r['cold_first_batch_s']:.1f} | {r['warm_batch_s']:.2f} | {r['posts_per_s']:.1f} "
            f"| {r['tokens_per_post']:.0f} | {100 * r['tokenize_share']:.1f} "
            f"| {r['rss_after_load_mb']:,.0f} | {r['peak_rss_mb']:,.0f} |"
        )


def environment() -> str:
    packages = ["torch", "transformers", "onnxruntime", "tokenizers", "numpy"]
    versions = ", ".join(f"{p} {version(p)}" for p in packages)
    return (
        f"{platform.platform()}, {platform.processor()}, {psutil.cpu_count(logical=False)} "
        f"cores / {psutil.cpu_count()} threads, {psutil.virtual_memory().total / 2**30:.1f} GiB, "
        f"Python {platform.python_version()}; {versions}"
    )


def max_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(a - b).max())


def check(args: argparse.Namespace) -> None:
    """Correctness, batch independence, runtime differences, truncation and preprocessing."""
    check_preprocessing()
    print(environment(), "\n")
    texts = POSTS
    for name, spec in MODELS.items():
        path = model_dir(spec)
        base = Scorer(spec, args.base_runtime, args.threads, spec.max_length)
        print(f"## {name}: {spec.repo}@{spec.revision[:7]}\n")

        config = json.loads((path / "config.json").read_text())
        print(f"- labels match the constants, problem_type={config.get('problem_type')}")
        reference = base.score(texts, 8)
        if spec.activation == "softmax":
            sums = reference.sum(axis=1)
            print(f"- softmax sums: min {sums.min():.7f}, max {sums.max():.7f}")
        else:
            print(
                f"- sigmoid label sums per post: {reference.sum(axis=1).min():.2f} to "
                f"{reference.sum(axis=1).max():.2f} (independent labels)"
            )

        from transformers import pipeline

        classifier = pipeline("text-classification", model=str(path), top_k=None)
        piped = np.array(
            [
                [{d["label"]: d["score"] for d in row}[label] for label in spec.labels]
                for row in classifier(texts)
            ]
        )
        print(f"- transformers pipeline vs this script: max |dp| {max_diff(piped, reference):.2e}")
        del classifier  # a second copy of the weights; at most two are loaded at once

        repeat = base.score(texts, 8)
        print(f"- repeated run, same batches: max |dp| {max_diff(repeat, reference):.2e}")
        alone = np.vstack([base.score([t], 1) for t in texts])
        unsorted = base.score(texts, 8, sort_by_length=False)
        print(f"- alone vs in sorted micro-batches of 8: max |dp| {max_diff(alone, reference):.2e}")
        print(f"- sorted vs unsorted batches: max |dp| {max_diff(unsorted, reference):.2e}")
        longs = [long_post("he", 20), long_post("en", 20)] * 3
        mixed = [base.score([t] + longs, 7, sort_by_length=False)[0] for t in texts]
        last = [base.score(longs + [t], 7, sort_by_length=False)[-1] for t in texts]
        print(
            f"- first in a batch of long posts vs alone: max |dp| "
            f"{max_diff(np.vstack(mixed), alone):.2e}"
        )
        print(
            f"- last in a batch of long posts vs alone: max |dp| "
            f"{max_diff(np.vstack(last), alone):.2e}"
        )

        for runtime in args.runtimes.split(","):
            other = Scorer(spec, runtime, args.threads, spec.max_length).score(texts, 8)
            diff = np.abs(other - reference)
            same_top = float((other.argmax(axis=1) == reference.argmax(axis=1)).mean())
            line = (
                f"- {runtime} vs {args.base_runtime}: max |dp| {diff.max():.2e}, "
                f"mean {diff.mean():.2e}, same top label {same_top:.0%}"
            )
            if spec is EMOTIONS:
                thresholds = json.loads((path / "thresholds.json").read_text())
                cut = np.array([thresholds[label] for label in spec.labels])
                agree = float(((other >= cut) == (reference >= cut)).mean())
                line += f", same thresholded labels {agree:.2%}"
            print(line)

        lengths = [len(ids) for ids in base.tokenize(texts)]
        print(
            f"- tokens per synthetic post: median {statistics.median(lengths)}, max {max(lengths)}"
        )
        for language in FILLER:
            text = long_post(language, 20)
            full = len(base.tokenize([text], 100_000)[0])
            cuts = {}
            for max_length in (128, 256, 512, 1024):
                base.max_length = max_length
                cuts[max_length] = base.score([text], 1)[0]
            base.max_length = spec.max_length
            top = {k: spec.labels[int(v.argmax())] for k, v in cuts.items()}
            print(f"- long {language} post ({full} tokens), top label by max_length: {top}")

        raw = [
            "Thank you @user_a for the amazing talk today https://t.co/abc123 #grateful",
            "תודה רבה @user_b על ההרצאה המעולה https://example.com/talk #תודה",
        ]
        replaced = [preprocess(text) for text in raw]
        print(
            f"- links and mentions replaced by placeholders: max |dp| "
            f"{max_diff(base.score(raw, 2), base.score(replaced, 2)):.2e}"
        )
        emoji = base.score(["Just got the job offer!!! 🎉🎉", "עוד פקק של שעה. פשוט מושלם 🙄"], 2)
        plain = base.score(["Just got the job offer!!!", "עוד פקק של שעה. פשוט מושלם"], 2)
        print(f"- emoji removed: max |dp| {max_diff(emoji, plain):.2e}")
        empty = base.score(["", " "], 2)
        print(
            f"- empty text: top label {spec.labels[int(empty[0].argmax())]} "
            f"({empty[0].max():.2f}), tokens {base.tokenize([''])[0]}"
        )
        print()

    from tokenizers import Tokenizer
    from transformers import AutoTokenizer

    probes = POSTS + [long_post("he", 20), long_post("en", 20)]
    ids = {}
    print("## tokenizers\n")
    for name, spec in MODELS.items():
        path = model_dir(spec)
        auto = AutoTokenizer.from_pretrained(path)
        fast = Tokenizer.from_file(str(path / "tokenizer.json"))
        # tokenizer.json stores the truncation length; the two files differ only there.
        print(f"- {name}: tokenizer.json truncates at {fast.truncation['max_length']}")
        ids[name] = [auto(t)["input_ids"] for t in probes]
        truncated = [
            auto(t, truncation=True, max_length=spec.max_length)["input_ids"] for t in probes
        ]
        same = truncated == [e.ids for e in fast.encode_batch(probes)]
        print(f"- {name}: tokenizers alone gives the same ids as transformers: {same}")
    same_file = sha256(model_dir(SENTIMENT) / "tokenizer.json") == sha256(
        model_dir(EMOTIONS) / "tokenizer.json"
    )
    print(
        f"- the two models: same tokenizer.json bytes {same_file}, "
        f"same ids on every synthetic text {ids['sentiment'] == ids['emotions']}"
    )


def review(args: argparse.Namespace) -> None:
    """Scores a local CSV with a `text` column into a CSV for a manual read with the researcher."""
    import csv

    with open(args.input, encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise SystemExit(f"{args.input} has no rows to score")
    texts = [preprocess(row["text"]) for row in rows]
    sentiment = Scorer(SENTIMENT, args.runtime, args.threads, SENTIMENT.max_length)
    emotions = Scorer(EMOTIONS, args.runtime, args.threads, EMOTIONS.max_length)
    sentiment_scores = sentiment.score(texts, 8)
    emotion_scores = emotions.score(texts, 8)
    # One token past the limit is enough to tell a cut post from one that fits exactly.
    for name, scorer in (("sentiment", sentiment), ("emotions", emotions)):
        limit = scorer.spec.max_length
        for row, ids in zip(rows, scorer.tokenize(texts, limit + 1), strict=True):
            row[f"truncated_for_{name}"] = str(len(ids) > limit)
    thresholds = json.loads((model_dir(EMOTIONS) / "thresholds.json").read_text())
    for row, scores, emotion in zip(rows, sentiment_scores, emotion_scores, strict=True):
        row.update(
            {
                f"sentiment_{label}": f"{p:.3f}"
                for label, p in zip(SENTIMENT.labels, scores, strict=True)
            }
        )
        ranked = sorted(zip(EMOTIONS.labels, emotion, strict=True), key=lambda pair: -pair[1])
        row["emotions_above_threshold"] = "; ".join(
            f"{label} {p:.2f}" for label, p in ranked if p >= thresholds[label]
        )
        row["top_3_emotions"] = "; ".join(f"{label} {p:.2f}" for label, p in ranked[:3])
        row.update(reviewer_sentiment="", reviewer_emotions="", reviewer_note="")
    with open(args.output, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(required=True)
    commands.add_parser("download").set_defaults(run=download)

    check_parser = commands.add_parser("check")
    check_parser.add_argument("--threads", type=int, default=6)
    check_parser.add_argument("--base-runtime", choices=RUNTIMES, default="torch")
    check_parser.add_argument("--runtimes", default="onnx,onnx-int8", help="compared with the base")
    check_parser.set_defaults(run=check)

    measure_parser = commands.add_parser("measure")
    measure_parser.add_argument("--runtime", choices=RUNTIMES, required=True)
    measure_parser.add_argument("--models", default="sentiment,emotions")
    measure_parser.add_argument("--threads", type=int, default=6)
    measure_parser.add_argument("--micro-batch", type=int, default=8)
    measure_parser.add_argument("--mix", default="posts")
    measure_parser.add_argument("--posts", type=int, default=256)
    measure_parser.add_argument("--repeats", type=int, default=3)
    measure_parser.set_defaults(run=measure)

    sweep_parser = commands.add_parser("sweep")
    sweep_parser.add_argument("--runtimes", default="torch,onnx")
    sweep_parser.add_argument("--models", default="sentiment,emotions", help="';' between sets")
    sweep_parser.add_argument("--threads", type=int, default=6)
    sweep_parser.add_argument("--micro-batches", type=int, nargs="+", default=[1, 16, 32])
    sweep_parser.add_argument("--mixes", default="posts")
    sweep_parser.add_argument("--posts", type=int, default=256)
    sweep_parser.add_argument("--repeats", type=int, default=3)
    sweep_parser.add_argument("--out", help="also append each row as JSON to this file")
    sweep_parser.set_defaults(run=sweep)

    review_parser = commands.add_parser("review")
    review_parser.add_argument("input", help="a local CSV with a text column")
    review_parser.add_argument("output", help="a local CSV, outside the repo")
    review_parser.add_argument("--runtime", choices=RUNTIMES, default="onnx")
    review_parser.add_argument("--threads", type=int, default=6)
    review_parser.set_defaults(run=review)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
