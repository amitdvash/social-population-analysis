# 0006: Emotions module: models, runtime, preprocessing, result schema and aggregation (Issue #120)

Date: 13/12/2026 · Revisit: when the server measurements (#124, #128) disagree with the local ones below,
when a model revision changes, or when Noa changes a research decision in "Open research decisions".

Builds on `docs/adr/analysis-module-contract.md` (ADR 0005), whose contract this module follows without
changes to the engine, the store or the jobs. Measurements: `backend/scripts/benchmark_emotions.py`, except the
ones marked *one-off*, which "One-off measurements" lists with their conditions.

**Validation status: open.** Every score and measurement here comes from synthetic posts on a local laptop. No
lab post has been scored. The research validation #120 asks for, scoring 200 lab posts and reading 50 of them
with Noa, has not been done, so nothing here says how good the scores are on real posts. #120 stays open until
it is done, and its results are recorded here.

## Context

FR-12 asks for emotion scores per author and per population. Noa approved two models, a sentiment model and
an emotions model. ADR 0005 requires a batch, and `build_processor` plus the first batch, to finish in under 10
minutes (decision 3), an explicit result schema (decision 4) and provenance for everything that affects the
output (decision 5). The server runs one `worker-heavy` with `mem_limit: 6g` and `OMP_NUM_THREADS=6` on 8 cores,
which it shares with `ollama` (`docker-compose.prod.yml`, `docs/team-guide.md`). It has no GPU.

Scores are research estimates of what a text expresses, never a diagnosis of its writer.

## The models, as checked at the pinned revisions

| | Sentiment | Emotions |
|---|---|---|
| Repository | `Horizon-Labs/multilingual-sentiment-base` | `Horizon-Labs/multilingual-emotions-base` |
| Revision | `527798bdff86b0e3edf1df2a61361879ca41e7ec` | `e45e74a580a979d0be0fa6e2576da93e3ce759d2` |
| Labels, in output order | `negative`, `neutral`, `positive` | 28 GoEmotions labels: 27 emotions, `admiration` … `surprise`, then `neutral` (index 27) |
| Output | one class: softmax, sums to 1 | independent labels (`problem_type: multi_label_classification`): sigmoid per label |
| Trained on | about 433k web texts and synthetic posts in many languages, Hebrew included, with soft labels from an LLM teacher; 512 tokens | GoEmotions (English Reddit) plus its machine translation into 35 languages, Hebrew included; 256 tokens |
| Extra files | — | `thresholds.json` (per label, tuned on English GoEmotions validation), `ekman_mapping.json` |

Both are ModernBERT encoders fine-tuned from `jhu-clsp/mmBERT-base`. Each has 307.5M fp32 parameters, of which
about 197M are the 256k-token embedding table and 110M do the computation. Both are Apache-2.0, not gated, stored
as safetensors (no pickle) and run without `trust_remote_code`. Each repository ships its own ONNX export
(`onnx/model.onnx`, fp32, opset 17) and an int8 version (`onnx/model_quantized.onnx`) next to the weights. Each
also ships a `SHA256SUMS`. All 16 files we downloaded matched it.

The two `tokenizer.json` files differ only in their stored truncation (512 and 256). They give the same token ids
on every synthetic text.

What the cards do not cover:
- **Hebrew emotions:** no evaluation, because BRIGHTER has no Hebrew. The emotions model saw Hebrew only as
  machine translation.
- **Hebrew sentiment:** only the positive/negative MTEB set (macro-F1 0.833).
- **Sentiment `neutral`:** covers mixed opinions ("good but too expensive") as well as facts and questions.
- **Weakest emotions:** sarcasm is listed as a weakness. The weakest emotion labels are `relief`, `realization`,
  `disappointment`, `embarrassment`, `annoyance` and `nervousness`.

## Decision

1. **One `emotions` module with both models**, `batch_unit="POST"` on the `heavy` queue, as ADR 0005 sketches.
   `build_processor` loads both models once per attempt, and checks each `config.json` `id2label` against the
   labels in `constants.py`, so a model with other labels fails before any batch. The researcher gets sentiment
   and emotions from one run over the dataset.
   Both models run inside `worker-heavy`, from the cache #124 fills at deploy time. A run makes no network call
   and uses no external AI service, so the posts never leave the server.

2. **Runtime: ONNX Runtime on CPU, fp32, with each repository's `onnx/model.onnx`.** Tokenization uses the
   `tokenizers` library with each model's own `tokenizer.json`, so the worker needs neither torch nor transformers.
   Compared with PyTorch fp32 on the same inputs and threads (evidence below):
   - **Speed:** no clear difference. ONNX was 12% faster on short posts and as fast on long ones. On full-length
     posts it ran at 6.0–7.1 posts/s against torch's 6.3, and that spread is as large as any difference.
   - **Start-up:** import and loading took 7 s instead of 13–22 s.
   - **Memory:** 0.2 GiB less resident after loading. The peak was 0.1–0.3 GiB higher at micro-batch 8, and
     1.1 GiB higher at micro-batch 16 on long posts (decision 6).
   - **Scores:** they differed from torch by at most 2.4e-6.

   The deciding difference is the dependencies. The image and the CI dependency audit (`pip-audit` on `uv.lock`)
   gain `onnxruntime`, `tokenizers` and the few packages they need, instead of torch and transformers.

   onnxruntime does not read `OMP_NUM_THREADS`, which caps `worker-heavy` at 6 threads in the compose files. So
   the processor sets `intra_op_num_threads` itself, and `inter_op_num_threads=1`, as the script does. Otherwise
   onnxruntime would use one thread per core of the whole server. `config.settings` reads `OMP_NUM_THREADS` as
   `omp_num_threads`, so the 6 that `docker-compose.yml` already gives `worker-heavy` applies here too, with no
   second value to keep in step. Unset, as in local development, onnxruntime chooses.

3. **Precision: fp32.** The int8 files quantize only the embedding table. They lowered the peak by 1.6 GiB on
   full-length posts and by 1.1 GiB on long ones, but were no faster (5.7 posts/s against 6.0–7.1 on full-length
   posts). Their scores moved by up to 0.021, and 0.12% of the threshold decisions flipped. They are the fallback
   if the server runs short of memory.

4. **Maximum length: each model's training length, sentiment 512 tokens and emotions 256, cut from the end.**
   These are the values the `tokenizer.json` files already set. A post up to X's 280-character limit fits in
   both (Hebrew averaged 2.3 characters per token and English 3.2 on our synthetic posts, *one-off*). A longer
   post loses its end, and with it anything stated only at the end. In a 518-token English post and a 903-token
   Hebrew post, both negative only in their last sentence, sentiment's top label was `neutral` at every length up
   to 512. It became `negative` only at 1024 tokens. How many real posts are cut is not known yet: the pending
   read of lab posts will count them, for each model's limit.

5. **Preprocessing: links become `http` and mentions become `@user`. Nothing else changes.** Emoji, hashtags,
   punctuation, letter case and repeated characters stay, because they carry the emotion: removing the emoji from
   two short posts moved a sentiment score by up to 0.87.

   A link starts with `http://` or `https://`, or with `www.` at the start of a word, in any letter case. It
   runs over the characters a URL may hold, letters of any script included, so an emoji ends it. Closing
   punctuation (`.` `,` `!` `?` `:` `;`, quotes and brackets) at its end is not part of it. A mention is `@` and the
   Latin letters, digits and underscores after it, the characters of a name on X, unless one of them also comes
   right before the `@`, as in an email address.

   | Case | Input | Output |
   |---|---|---|
   | Emoji touching a link | `so angry https://t.co/abc😡😡` | `so angry http😡😡` |
   | Punctuation touching a link | `(see https://t.co/abc), wow!` | `(see http), wow!` |
   | Upper case, and `www.` | `HTTPS://T.CO/ABC and WWW.Example.com` | `http and http` |
   | Hebrew inside a link | `https://he.wikipedia.org/wiki/שלום` | `http` |
   | Bare domain: unchanged | `t.co/abc and example.com` | `t.co/abc and example.com` |
   | Mention and punctuation | `thanks @user_a!` | `thanks @user!` |
   | Mention after a Hebrew prefix | `תודה ל@user_b` | `תודה ל@user` |
   | Hebrew word touching a mention | `@user_aאיזה יופי` | `@userאיזה יופי` |
   | Email address: unchanged | `mail me@example.com` | `mail me@example.com` |
   | Everything else: unchanged | `SO happy!!! 🎉 #grateful` | `SO happy!!! 🎉 #grateful` |

   Known limits: a word typed right after a link, with no space, is taken as part of it, and a link that ends in
   `)` leaves the `)` behind. The script's `preprocess` implements these rules, and `check` fails if an example is
   not met. #122 implements them in `shared/text.py`, with the table as its test cases.

   With mean pooling every token weighs the same, so a link that splits into many tokens dilutes a short post.
   - **Replacing** links and mentions moved emotion scores by up to 0.09 in `check`, and by 0.10 in a *one-off*
     probe. In that probe, `annoyance` went from 0.05 to 0.15 in "@x you are a disgrace <link>", crossing its
     0.14 threshold.
   - **Deleting** them moved scores by up to 0.32 (*one-off*), and loses the fact that they were there.

   This shows the scores are sensitive to links. It does not show which form is more accurate. The
   placeholders follow the team guide's rule for this model and keep a link or a mention as one neutral token.
   The helpers go in `shared/text.py`, as `backend/AGENTS.md` asks, with a `PREPROCESSING_VERSION` constant
   next to them that goes into the provenance.
   - **Empty posts:** ingestion rejects empty texts and texts of spaces only, but keeps ones of only tabs or line
     breaks.
   - **Neutral cases:** a post that was only a link reaches the models as `http`. That, and empty or blank text,
     scored `neutral` (0.94–1.00, *one-off*).

6. **Inference inside a batch, which the engine does not see:**
   - Each model tokenizes the batch once.
   - The posts are sorted by token count and run in micro-batches of 8.
   - The scores are put back in input order.

   Sorting puts posts of similar length together, which reduces padding. On full-length and long posts, 8 was
   as fast as 16 or 32, or faster. Short posts were measured at 1, 16 and 32, not at 8. onnxruntime's memory
   arena keeps the largest buffers it has needed, so its peak grows with micro-batch size times length: on
   long posts, 3.4 GiB at 8 and 4.2 GiB at 16. The arena stays on: without it the peak stayed at 3.3 GiB, but
   full-length posts ran about 30% slower at micro-batch 8 (*one-off*). The micro-batch size is internal to the
   processor. `MODULE.batch_size`, the pipeline batch and the unit of progress, resume and cancellation, is a separate
   number: **256 posts**, so that a batch of posts that are all cut at the maximum length still finishes in
   under half the 10-minute limit of ADR 0005 decision 3.
   - Measured worst case: 258 s for 256 such posts.
   - The same batch with model loading, from process start: 262 s (4.4 minutes).
   - 256 posts of X's full length took 41 s, or 48 s from process start.

   Cancelling (#104) and progress are checked between batches, so they also react within one batch. The cost
   is one part file of about 40 KB per 256 posts, ids included: about 3,900 files for a million posts (ADR
   0003, "Consequences").

7. **Result schema, version `"1"`:** one row per post, 33 columns:
   - `post_id` and `author_id`, non-null strings, as ADR 0005 requires.
   - `sentiment_negative`, `sentiment_neutral`, `sentiment_positive`, as `float32`.
   - `emotion_<label>` for the 28 labels, in the model's order, as `float32`.

   These are the probabilities after each model's activation. Nothing derived is stored: no predicted label,
   threshold result, Ekman group or polarity. #125 derives them when results are read, so a change in a rule
   never needs a new run. `float32` keeps about 7 significant digits, far below the batch noise. A post costs
   124 bytes of scores before compression, plus its two ids.

8. **Tolerance: 1e-4 absolute on every probability.** #122 uses it to test that a post's scores do not depend
   on its batch (ADR 0005 decision 3). The cases measured were a post alone, among short posts or among long
   ones, first or last, sorted or not, ONNX against torch, and our code against the transformers `pipeline`.
   - **ONNX batch composition:** moved a score by at most 3.6e-7.
   - **Any comparison:** the largest difference was 4.3e-6 (the `pipeline` against ONNX).

   The tolerance is 23 times the largest difference, and still 100 times below 0.01, the finest step a
   researcher reads (the thresholds in `thresholds.json` are on a 0.02 grid). Repeated runs on the same batches
   gave identical scores.

9. **Provenance** (`RunMetadata.config["provenance"]`, ADR 0005 decision 5):

   ```json
   {"models": {"Horizon-Labs/multilingual-sentiment-base": "527798bd…",
               "Horizon-Labs/multilingual-emotions-base": "e45e74a5…"},
    "runtime": "onnxruntime-cpu", "weights": "onnx/model.onnx", "precision": "fp32",
    "libraries": {"onnxruntime": "1.32.0", "tokenizers": "0.23.3"},
    "max_length": {"sentiment": 512, "emotions": 256}, "preprocessing": "1"}
   ```

   The revision fixes every file of a model, its tokenizer included, so no separate tokenizer fingerprint is
   needed. `libraries` holds the installed versions, read when the job starts (`importlib.metadata.version`), so
   they always match what runs.

   A resume refuses a run whose values differ (`run_config_changed`). So no run mixes two versions: after a deploy
   that upgrades `onnxruntime` or `tokenizers`, an unfinished run cannot be resumed and has to start again.
   Upgrade them when no emotions run is unfinished. How much an upgrade moves the scores was not measured, only a
   change of runtime (ONNX against torch, 2.4e-6). #122's opt-in test compares a few fixed expected scores at
   1e-4, to run by hand before merging such an upgrade.

   A code change that alters the output without changing these values needs a new `version`, or a new
   `preprocessing` for a change in `shared/text.py`. The SHA256 of the files is checked once, when
   #124 puts them in the worker's model cache, not on every load (hashing 2.5 GB takes seconds).

10. **What #125 derives when results are read.** #125 runs in the API, which has no model cache (#124), so
    #122 copies `thresholds.json` and `ekman_mapping.json` into `emotions/constants.py`, with the revision they
    come from. They are the model's own data. How they are used is a research decision, and **none of the rules
    below is final**: they are proposals for Noa.

    Two of them have more than one reasonable reading, with different results. #125 does not implement them
    until Noa decides (items 1 and 2 in "Open research decisions"):
    - **Ekman groups:** which labels belong to which group is known (`ekman_mapping.json`, as in the GoEmotions
      paper, with `neutral` in no group). The card takes the highest label score in the group, for one text. For
      an author, the order of that maximum and the mean is open.
    - **Presence of an emotion:** what makes an emotion "present" in a post, and what presence means for an
      author and for a population.

    The others are unambiguous, and #125 can build them as written. Noa still has to confirm them (items 3 and
    4), and a change needs no new run:
    - Polarity: `sentiment_positive - sentiment_negative`, from -1 to 1.
    - A score per author is the mean over the author's posts. A score per population is the mean over its
      authors, so each author counts once.
    - Authors without a population form their own group.

## Benchmark evidence

Local laptop, not the server: Windows 11, Intel i7-1165G7 (4 cores, 8 threads), 15.7 GiB, Python 3.12.16,
torch 2.15.0+cpu, transformers 5.27.0, onnxruntime 1.32.0, tokenizers 0.23.3. Both models are in one process,
with 6 threads. Each configuration ran in a fresh process. Warm figures are the median of the repeats, after
one cold batch.

| Runtime | Posts | Micro-batch | Load s | Warm posts/s | Peak RSS GiB |
|---|---|---|---|---|---|
| torch fp32 | short (15 tokens) | 16 | 13.6 | 30.1 | 3.1 |
| ONNX fp32 | short (15 tokens) | 16 | 6.6 | 33.7 | 3.25 |
| torch fp32 | full (78 tokens) | 8 | 10.4 | 6.3 | 3.05 |
| ONNX fp32 | full (78 tokens) | 8 | 6.3–6.5 | 6.0–7.1 | 3.25 |
| ONNX int8 | full (78 tokens) | 8 | 5.0 | 5.7 | 1.6 |
| torch fp32 | long (512 / 256) | 8 | 9.6 | 1.0 | 3.1 |
| ONNX fp32 | long (512 / 256) | 8 | 6.3 | 1.0 | 3.4 |
| ONNX fp32 | long (512 / 256) | 16 | 6.5 | 1.0 | 4.2 |
| ONNX int8 | long (512 / 256) | 8 | 3.9 | 1.0 | 2.3 |

- **Units:** posts/s counts posts through both models. Load time is both models, and import adds 0.2 s for
  ONNX and 4–7 s for torch.
- **Repeat variation:** the same configuration varied by up to 18% between runs on this laptop (ONNX, full
  posts: 7.1 and 6.3 posts/s in the sweeps, 6.0 in the one-off arena run).
- **Threads:**
  - 4 threads ran as fast as 6, because the laptop has 4 physical cores. The server has 8.
  - ONNX runs one operator at a time (`inter_op_num_threads=1`). torch keeps its default inter-op threads.
    The effect of that setting on torch was not measured.
- **One model at a time,** on long posts: sentiment ran at 1.4 posts/s and emotions at 3.1 posts/s. Its 512
  tokens make sentiment two thirds of the cost of a long post.
- **Pipeline batch of 256 posts, ONNX fp32, micro-batch 8:**

  | Posts | From process start to the end of the first batch | Warm batch |
  |---|---|---|
  | Full length | 48 s | 41 s |
  | All cut at the maximum length | 262 s | 258 s |

Consistency (`check`, run once with each base, `--base-runtime torch` and `--base-runtime onnx`). The cells
give the max abs diff for sentiment / emotions.

| Comparison | torch base | ONNX base |
|---|---|---|
| The same batches run twice | 0 / 0 | 0 / 0 |
| A post alone vs in a sorted micro-batch of 8 | 4.2e-7 / 1.9e-6 | 7.5e-8 / 3.6e-7 |
| Sorted vs unsorted micro-batches | 3.1e-7 / 2.0e-6 | 1.7e-8 / 6.0e-8 |
| First or last in a micro-batch of long posts vs alone | 6.0e-7 / 4.0e-6 | 7.5e-8 / 3.6e-7 |
| Our code vs the transformers `pipeline` | 4.2e-7 / 1.9e-6 | 6.0e-7 / 4.3e-6 |
| The other runtime (ONNX fp32 / torch) | 3.6e-7 / 2.4e-6 | 3.6e-7 / 2.4e-6 |
| ONNX int8 | 5.9e-3 / 2.1e-2 (99.88% same threshold decisions) | — |

The `tokenizers` library alone gave the same ids as transformers at each model's maximum length.

The pipeline comparison confirms the activations: it picks softmax for sentiment and sigmoid for emotions from
each `config.json`. Sentiment probabilities summed to 1 within 1e-7.

Memory: `peak RSS` is the process's peak working set. `RSS after load` includes Python and the libraries.
DuckDB runs in the same worker and is capped at 2 GB (`DUCKDB_MEMORY_LIMIT`).
- **Files vs memory:** 2.5 GB of ONNX files on disk become 2.5 GiB of resident memory once both are loaded,
  Python and the libraries included. The peak is 3.25 GiB during loading, and up to 3.4 GiB during inference at
  micro-batch 8.
- **Budget:** 3.4 GiB plus DuckDB's whole cap is 5.4 GiB, under the 6 GiB `mem_limit: 6g`. That leaves about
  0.6 GiB for what the cap does not count.
- **Platform:** a Windows working set is not a Linux cgroup's count, so #124 measures it again on the server.

### One-off measurements

These were run once, outside the script's commands, so the script does not reproduce them. Same laptop, versions
and pinned models as above, synthetic posts only. Read them as indications, not as results to compare against.

| Measurement | Conditions | Result |
|---|---|---|
| Characters per token (decision 4) | the script's 30 short posts (16 with Hebrew, 14 without), their tokenizer, start and end tokens counted | 2.3 with Hebrew, 3.2 without |
| Links and mentions replaced or deleted (decision 5) | 5 posts with links or mentions, ONNX fp32, 6 threads, each scored as is, replaced and deleted | largest change 0.10 replaced, 0.32 deleted |
| A link only, empty and blank text (decision 5) | `http`, an empty string and one space, ONNX fp32, 6 threads | top label `neutral` in both models, 0.94–1.00 |
| Memory arena off (decision 6) | ONNX fp32, 6 threads, micro-batch 8, 128 full-length posts, median of 2 warm batches, one process per setting | 4.1 posts/s off, 6.0 on; peak 3.3 GiB in both |
| Memory arena off, long posts (decision 6) | the same, 64 long posts, micro-batches 8 and 16 | 1.05 posts/s and a 3.3 GiB peak in both |

## Rejected alternatives

- **PyTorch and transformers:** the same scores, to 2.4e-6, and no clear difference in speed. They were twice as
  slow to start, and mean a larger image and dependency audit. Their only gain was a peak 0.1–0.3 GiB lower at
  micro-batch 8.
- **ONNX int8:** saves memory, but was no faster, and changed scores by up to 0.021 and 0.12% of threshold
  decisions. fp32 fits the memory limit, so int8 stays a fallback.
- **Two modules, one per model:** two runs and two passes over the dataset for one research question. Their
  results would also need joining before they could be read together. One module needs both models in memory,
  which fits (decision 2).
- **Loading one model at a time:** saves about one model's memory, but each batch would load a model again, or
  the dataset would be read twice.
- **One tokenization for both models:** the two tokenizers give the same ids, but tokenization took 0.1% of the
  time, so sharing it saves nothing.
- **Sentiment derived from the emotion model** (an option in `docs/current-state-and-requirements.md`): Noa
  approved a dedicated sentiment model, which was trained for the three classes.
- **Storing logits:** not needed for the current research questions. The probabilities are enough to derive
  every view above. They are not a lossless substitute: softmax drops a constant, and inverting the sigmoid loses
  precision near 0 and 1.
- **Storing labels, Ekman groups or polarity:** derived values whose rules are still open with Noa. Storing them
  would fix those rules in `version`.
- **`float16`:** halves the size, but quantizes scores to steps of about 5e-4 near 1, coarser than the
  tolerance.
- **A long table (one row per post and label):** 31 times the rows for the same numbers. The wide, fixed schema
  is what ADR 0005 decision 4 asks for.

## Consequences

- **#122:**
  - The processor and the constants as above, the thresholds and the Ekman mapping included.
  - Dependencies: `onnxruntime` and `tokenizers`, not torch.
  - The thread count comes from `OMP_NUM_THREADS`, through `config.settings` (decision 2).
  - `preprocess` in `shared/text.py`, tested with the table in decision 5.
  - The models are read from `MODELS_DIR`, see "Where the models are", below.
  - A label check when the processor is built, and the 1e-4 tolerance.
  - Unit tests use a fake model, and one opt-in test runs the real models.
- **#123:**
  - The declaration, `MODULE` in `emotions/constants.py`: `batch_unit="POST"`, `batch_size=256`.
  - The run parameters, `EmotionsRunParams(AnalysisParams)`: `dataset_id` and nothing else. The models, maximum
    lengths, precision and preprocessing are the module's configuration, recorded in the provenance, and not
    the researcher's choice. Thresholds and groups are applied on read, so they are not run parameters either.
    FR-7 also asks that a run can be limited to one population. No run supports that yet and no issue covers it.
    It belongs in the shared `AnalysisParams`, for every module, so it is listed for Amit and not added here.
  - The `JOB_TYPES` entry: `queue=JobQueue.HEAVY`, `timeout_seconds=48 * 3600`.
  - The provenance of decision 9, the library versions included.
- **Large datasets do not fit in one 48-hour attempt.** At the local 6.0–7.1 posts/s, 48 hours covers 1.0–1.2
  million full-length posts. 3 million would take 4.9–5.8 days: the job stops twice as `failed` at its timeout,
  a project member resumes it each time from its finished batches (`jobs.md`), and no other heavy job runs
  meanwhile, because there is one heavy worker. This is a known limit, not solved here. #128 measures the
  server's speed and sets the timeout, and #135 studies how heavy jobs share the server.
- **#124:**
  - The cache holds about 2.5 GB, not the 6.3 GB of all the files:
    - `config.json`, `tokenizer.json` and `onnx/model.onnx` of each model;
    - `SHA256SUMS`, to check the files against when the cache is filled.
  - The server smoke test measures the real `worker-heavy`, see "Server measurements", below.
- **#125:** the derivations of decision 10. The Ekman and presence aggregations wait for Noa.
- **#128:** sets the batch size and timeout from the server's own numbers. Ollama shares the CPU, so the server
  may be slower than this laptop while a questionnaire runs.
- **Out of date** (listed for Amit, not edited here):
  - `docs/current-state-and-requirements.md`: the technology table, where sentiment is "to be decided" and
    emotions are "model under evaluation", the "Emotion classification" paragraph, where the model "will be
    chosen", and the "Sentiment" paragraph, about deriving it from emotions.
  - `infra/README.md`, "Outbound access": jobs reach Hugging Face for the emotion model weights. Here only #124's
    deploy step does.
  - The ADR 0005 example: it stores `ekman_<group>` columns, which decision 7 replaces with derivation on read.
  - `docs/requirements/jobs.md`, "The heavy worker cannot starve the API": it says `OMP_NUM_THREADS=6` caps the
    threads, which onnxruntime ignores (decision 2).
  - `docs/team-guide.md` needs no change: its preprocessing rule matches decision 5. Its open question about
    which emotions to measure is "Open research decisions" item 5.

### Where the models are: the contract between #122 and #124

#122 writes the code that loads the models, and #124 puts them on the server. What both must keep:
- **One place, read-only.** `worker-heavy` gets the files through its own mount. It is outside `./data`, which
  the nightly backup copies (#72) and every backend service mounts. The API and the light workers do not get it.
- **Readable by uid 1000,** the user the backend image runs as (`backend/Dockerfile`).
- **The revision is part of the path,** so files of another commit are never loaded under the pinned name.
- **The location comes from `config.settings`,** never from `os.environ` (`backend/AGENTS.md`), and is in
  `.env.example`.
- **The worker never downloads.** #124's deploy step fills the cache and checks `SHA256SUMS`. If a file is
  missing, `build_processor` fails before the first batch.

**Decision (Ran, #122): a plain folder.** The setting is `models_dir`, from the environment variable
`MODELS_DIR`, and defaults to `<repo root>/models` (ignored by git). The layout is
`<models_dir>/<org>/<name>/<revision>/<file>`, for example
`models/Horizon-Labs/multilingual-sentiment-base/527798bd…/onnx/model.onnx`, with the files listed under
"#124" below, each at its own path inside the revision folder. The code only opens files, so it has no way to reach
the network, and it needs no Hugging Face library or environment variable. #124 fills this layout, for example
with a download into `--local-dir`, and mounts `MODELS_DIR` read-only into `worker-heavy`.

The Hugging Face hub layout, resolved with `huggingface_hub`, was rejected: the library would have to be forced
offline, and it reads its own environment variables (`HF_HOME`, `HF_HUB_OFFLINE`).

The opt-in test of #122 (`tests/emotions/test_real_models.py`, marker `real_models`, deselected by default) runs
the real models from `MODELS_DIR`: `MODELS_DIR=<models folder> uv run pytest -m real_models
tests/emotions/test_real_models.py`.

### Server measurements

The server numbers come from the real worker, in #124's smoke test and #128's full run: an emotions job started
through the API and run by `worker-heavy`, with its image, its memory limit and the other services running.
Recorded here: model loading time, the first batch, posts/s and the container's peak memory.

The script does not run on the server. Its environment installs torch and transformers, which do not enter the
production image, and the image does not contain `backend/scripts/`.

## Open research decisions (Noa)

These do not block #122–#124, which store only probabilities. Items 1 and 2 must be closed before #125
implements the aggregation that depends on them. The rest shape #125 and the screen (#127):

1. **Presence of an emotion.**
   - *In a post:* its score reaches the label's threshold in `thresholds.json` (tuned on English Reddit), or a
     single 0.5, or no presence at all, only mean scores.
   - *For an author:* the share of the author's posts where it is present, or a yes/no (in at least one post, or
     when the mean score reaches the threshold).
   - *For a population:* the mean of its authors' shares, or the share of its authors with a "yes".
   - *For an Ekman group,* which has no threshold of its own: present when any of its labels is, or not defined.
   - Our proposal: the label's threshold, then shares at both levels, and a group is present when any of its
     labels is.
2. **Ekman score of an author and a population.**
   - *The order:* the highest label in each post and then the mean over posts, or each label's mean over posts
     and then the highest. For two posts with anger and annoyance (both in the anger group) at 0.9 / 0.1 and
     0.1 / 0.9, the first gives 0.9 and the second 0.5. The first measures how strongly the posts express any
     emotion of the group, the second how strong its leading emotion is.
   - *The rule itself:* the highest score in the group (the card's rule), or another one. Also, whether
     `neutral` is shown next to the six groups.
   - Our proposal: the highest label in each post, then the mean over the author's posts, then the mean over
     authors. The card defines its rule for one text.
3. **Polarity:** whether `positive − negative` is a useful single number, or whether the three sentiment shares
   are shown as they are.
4. **Author weighting:** confirm that each author counts once in a population mean, rather than each post. Also,
   whether authors with very few posts are left out, and from how many posts an author counts.
5. **Default emotions on the screen:** the open question in `docs/team-guide.md`.
6. **Quality:** whether the scores are good enough for population-level research, in Hebrew and in English.
   This needs the manual read of lab posts, which has not been done yet ("Validation status").

## Out of scope

- The module itself (#122, #123), the model cache (#124), aggregation and downloads (#125), and the screen
  (#127).
- Trends over time.
- Retrying a failed post.
- A GPU.
