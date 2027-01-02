"""Answers a questionnaire for synthetic authors on an Ollama of its own, and prints the speed.

It uses the application's prompts, post selection, Ollama client and reply check. The client
limits the requests of the whole installation (OLLAMA_NUM_PARALLEL), through Redis; here that and
the pause after a request are off, to measure any number at once without Redis.
"""

import argparse
import contextlib
import json
import os
import re
import socket
import statistics
import subprocess
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from gpu import GpuMonitor

from src.clients.llm import ollama
from src.clients.llm.exceptions import LLMRequestError, LLMTimeoutError, LLMUnavailableError
from src.config import settings
from src.datasets.parquet_dao import ParquetDAO
from src.questionnaires import processor
from src.questionnaires.exceptions import InvalidResponseError
from src.questionnaires.schemas import DEFAULT_POSTS_PER_AUTHOR, TEXT_LIMITS, TextSize
from src.questionnaires.service import load_questionnaire
from src.shared.batch_source import AuthorBatchSource

QUESTIONNAIRE = "big_five_demo"
SERVER_START_SECONDS = 60


@contextlib.contextmanager
def ollama_server(binary: Path, parallel: int, device: str, log: Path) -> Iterator[str]:
    """Start Ollama on a free port, so other jobs on the machine are not in the way."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{probe.getsockname()[1]}"
    env = os.environ | {"OLLAMA_HOST": address, "OLLAMA_NUM_PARALLEL": str(parallel)}
    if device == "cpu":
        env["CUDA_VISIBLE_DEVICES"] = "-1"
    with log.open("w") as log_file:
        server = subprocess.Popen([str(binary), "serve"], env=env, stderr=log_file)
    try:
        url = f"http://{address}"
        deadline = time.monotonic() + SERVER_START_SECONDS
        while True:
            with contextlib.suppress(httpx.TransportError):
                httpx.get(f"{url}/api/tags")
                break
            if server.poll() is not None or time.monotonic() > deadline:
                raise SystemExit(f"Ollama did not start; see {log}")
            time.sleep(0.5)
        yield url
    finally:
        server.terminate()
        server.wait()


def model_gib(url: str) -> float:
    """How much memory the loaded model takes; fails if Ollama is no longer running."""
    (model,) = httpx.get(f"{url}/api/ps").json()["models"]
    return round(model["size"] / 1024**3, 1)


def model_on_gpu_gib(server_log: Path) -> float:
    """How much of the model is on the GPU, from Ollama's log.

    Not from size_vram of /api/ps: on some processors without a GPU it counts memory for the
    processor's own matrix unit (AMX).
    """
    buffers = re.findall(r"(\S+) model buffer size = +([\d.]+) MiB", server_log.read_text())
    return round(sum(float(mib) for name, mib in buffers if name.startswith("CUDA")) / 1024, 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--ollama", type=Path, required=True, help="the ollama program")
    parser.add_argument("--model", required=True)
    parser.add_argument("--authors", type=int, required=True)
    parser.add_argument("--parallel", type=int, required=True)
    parser.add_argument("--device", choices=["cpu", "gpu"], required=True)
    parser.add_argument("--threads", type=int, required=True, help="Ollama's CPU threads")
    parser.add_argument("--server-log", type=Path, required=True)
    args = parser.parse_args()

    questionnaire = load_questionnaire(QUESTIONNAIRE)
    system = processor.build_system_prompt(questionnaire)
    prompts = []
    for batch in AuthorBatchSource(ParquetDAO(args.dataset), 1).iter_batches():
        ((_, posts),) = processor.iter_authors(batch.table)
        selected = processor.select_posts(
            posts,
            questionnaire,
            DEFAULT_POSTS_PER_AUTHOR,
            TEXT_LIMITS[TextSize.STANDARD].max_posts_bytes,
        )
        prompts.append(processor.build_user_prompt(selected, questionnaire))
    # One more than measured: the first loads the model.
    warm_up, *measured = prompts[: args.authors + 1]
    if len(measured) < args.authors:
        raise SystemExit(f"the dataset has only {len(prompts)} authors")

    ollama.take_slot = lambda *_: contextlib.nullcontext()
    ollama.PAUSE_FOR_OTHER_RUNS = 0

    class Provider(ollama.OllamaProvider):
        # Ollama picks its threads from the whole machine, not from the job's share of it.
        options = ollama.OllamaProvider.options | {"num_thread": args.threads}

    def ask(user: str) -> tuple[str, float]:
        started = time.perf_counter()
        try:
            reply = provider.complete(
                model=args.model, system=system, user=user, options=provider.options
            )
            processor.parse_reply(reply, "author", questionnaire, [], "ollama")
            outcome = "valid"
        except InvalidResponseError:
            outcome = "invalid"
        except LLMTimeoutError:
            outcome = "timed_out"
        except (LLMRequestError, LLMUnavailableError):
            outcome = "failed"
        return outcome, time.perf_counter() - started

    server = ollama_server(args.ollama, args.parallel, args.device, args.server_log)
    with server as url, GpuMonitor() as monitor:
        settings.ollama_url = url
        provider = Provider()
        load_outcome, load_seconds = ask(warm_up)
        if load_outcome in ("failed", "timed_out"):
            raise SystemExit(f"the first request, which loads the model, {load_outcome}")
        on_gpu_gib = model_on_gpu_gib(args.server_log)
        if args.device == "gpu" and on_gpu_gib == 0:
            raise SystemExit("Ollama loaded the model without the GPU")
        started = time.perf_counter()
        with ThreadPoolExecutor(args.parallel) as executor:
            answers = list(executor.map(ask, measured))
        seconds = time.perf_counter() - started
        # Fails if Ollama stopped on the way, for example for lack of memory. Its requests failed
        # at once, so the numbers would describe nothing.
        memory_gib = model_gib(url)

    outcomes = Counter(outcome for outcome, _ in answers)
    answered = outcomes["valid"] + outcomes["invalid"]
    if answered == 0:
        raise SystemExit(f"no author was answered: {dict(outcomes)}")
    times = [taken for _, taken in answers]
    print(
        json.dumps(
            {
                "authors": len(answers),
                "load_s": round(load_seconds, 1),
                "seconds": round(seconds, 1),
                "authors_per_minute": round(60 * answered / seconds, 2),
                "median_s_per_author": round(statistics.median(times), 1),
                "slowest_s": round(max(times), 1),
                "invalid": outcomes["invalid"],
                "timed_out": outcomes["timed_out"],
                "failed": outcomes["failed"],
                "model_gib": memory_gib,
                "model_on_gpu_gib": on_gpu_gib,
                **monitor.summary(),
            }
        )
    )


if __name__ == "__main__":
    main()
