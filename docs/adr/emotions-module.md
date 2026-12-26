# 0006: Emotions module: models, runtime, preprocessing, result schema and aggregation (Issue #120)

Date: 13/12/2026, provisional aggregation rules and #124's server measurements added 15/12/2026, provisional
rules for scores over time added 16/12/2026 · Revisit:
when the server measurements (#124, #128) disagree with the local ones below, when a model revision changes, or
when Noa confirms or changes a research decision in "Open research decisions".

Builds on `docs/adr/analysis-module-contract.md` (ADR 0005), whose contract this module follows without
changes to the engine, the store or the jobs. Measurements: `backend/scripts/benchmark_emotions.py`, except the
ones marked *one-off*, which "One-off measurements" lists with their conditions.

**Validation status: open.** Every score and measurement here comes from synthetic posts: on a local laptop,
and on the server for #124's operational check ("Server measurements"). No lab post has been scored. The
research validation #120 asks for, scoring 200 lab posts and reading 50 of them with Noa, has not been done,
so nothing here says how good the scores are on real posts. #120 stays open until it is done, and its results
are recorded here.

**Two kinds of decision.** Decisions 1–9 and the first part of decision 10 are engineering decisions, based on
the measurements below. The aggregation rules in decision 10 are **provisional research decisions**, adopted
on 15/12/2026 so that #125 can be built, and pending validation with Noa ("Open research decisions"). So are the
rules for scores over time ("Addendum: scores over time"), adopted on 16/12/2026 so that #174 can be built.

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
   Both models run inside `worker-heavy`, from the cache the emotions feature's setup job fills (#196; #124
   filled it at deploy time). A run makes no network call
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
   the feature's setup job (#196) puts them in the worker's model cache, not on every load (hashing 2.5 GB
   takes seconds).

10. **What #125 derives when results are read.**

    *Engineering:*
    - #125 computes every view below from the stored per-post probabilities, when results are read. Nothing
      derived is stored (decision 7).
    - #125 runs in the API, which has no model cache (#124), so #122 copied `thresholds.json` and
      `ekman_mapping.json` into `emotions/constants.py` (`EMOTION_THRESHOLDS`, `EKMAN_MAPPING`), with the revision
      they come from.
    - Every read (a page of authors, the list of populations, a download) aggregates the whole run from its
      part files. On a laptop, 1M posts in 3,907 part files took about 5–6 s per request, mostly to open the
      files (the same rows in one file: 0.15 s), and the time grows with the number of posts. #173 measures it on
      the server with #128's run and makes it faster, by caching the author table or merging the part files when
      a run succeeds.
    - **Temporary deviation, pending Amit's approval:** for a large run, these reads break `backend/AGENTS.md`'s
      rule that work over a few seconds runs as a job, not inside a request. The rule is unchanged; the deviation
      ends with #173.
    - The read over time ("Addendum: scores over time"), as JSON and as a download, is part of the same deviation
      and costs more: it also joins the dataset's whole `posts.parquet` for each post's date. Locally, 3M
      synthetic posts in 4 part files took about 6 s at every resolution, against about 1.4 s for the list of
      populations. #173 should cover it too. A cached author table does not help here, because periods need the
      date of each post.

    *Research, provisional until Noa validates them.* #125 implements these rules as written:
    - **The value of a post:**
      - Each of the 28 emotion labels and the 3 sentiment classes: its stored probability.
      - Ekman group `g`: the highest score among its labels in `EKMAN_MAPPING`, taken in each post before any
        mean: `ekman_g(post) = max(score of l in post, for l in g)`. This is the model card's rule for one text,
        and the mean then says how strongly an author's posts express any emotion of the group.
      - `neutral`: the emotion label as it is, shown as a seventh column next to the six groups. It belongs to
        no group.
      - Polarity: `sentiment_positive − sentiment_negative`, from −1 (negative) to 1 (positive).
    - **An author:** the arithmetic mean of the values of the author's posts, for every view.
    - **A population, by author (the default):** the arithmetic mean of its authors' values. Each author counts
      once, whatever the number of their posts.
    - **A population, by post (#234):** the arithmetic mean of its posts' values. Each post counts once, so an
      author with more posts weighs more. It is computed from the same author rows, in the same query, as
      `Σ post_count·mean / Σ post_count`, which equals the mean over the posts because every stored post has every
      score: the processor fails a batch with a NaN or infinite score before it is saved.
    - **Choosing the weighting:** `weighting=author|post` on `GET populations`, `GET populations/over-time` and
      their downloads, `author` when absent. Responses state it in `weighting`, the Excel About sheet in a
      "Weighting" row with its rules, and file names end in `-author-weighted` or `-post-weighted`. It does not
      apply to the authors, whose table and download are the same either way. It is chosen on the results page
      and kept in its URL (`?weighting=post`), not in the run's params: it changes no stored score, and
      `same_run_active` and resume compare params, so a run param would start a second, identical inference.
    - **Authors without a population** form a group of their own, computed like a population.
    - **No minimum number of posts:** every author with a post is included.
    - **Counts:** each author's row has `post_count`, and each population's row has `author_count`. A
      researcher can use them to leave out authors with few posts. The list of populations also gives the
      run's `post_count`, every post it scored, which a run limited to some populations (#185) needs (#225).
    - **No presence:** no view says whether an emotion is "present", and #125 does not use `EMOTION_THRESHOLDS`.
      This is deferred ("Open research decisions", item 4).
    - **Aggregation version:** #125 gives these rules a short identifier, starting at `"1"`, and raises it
      whenever a rule changes. The addendum on scores over time raised it to `"2"`, and the post weighting (#234)
      to `"3"`, one version for both weightings; by author, version 3 gives version 2's numbers bit for bit. Its API responses and the About sheet of its Excel downloads state it, next to
      the run's provenance. The About sheet also describes the rules in one line and says they are provisional.
      It is not part of the result schema or of `RunMetadata`: the rules are applied on read, so one run can be
      read under several versions. CSV downloads stay strictly tabular.

    Polarity is linear, so an author's polarity is also their mean positive score minus their mean negative
    score. The Ekman maximum is not linear, so the order matters.

    *Example.* Author A has two posts, and author B has one. Both are in one population.

    | | anger | annoyance | disapproval | Ekman anger | negative | positive | Polarity |
    |---|---|---|---|---|---|---|---|
    | A, post 1 | 0.9 | 0.1 | 0.0 | 0.9 | 0.8 | 0.1 | −0.7 |
    | A, post 2 | 0.1 | 0.9 | 0.0 | 0.9 | 0.5 | 0.2 | −0.3 |
    | **Author A** (`post_count` 2) | 0.5 | 0.5 | 0.0 | **0.9** | 0.65 | 0.15 | **−0.5** |
    | **Author B** (`post_count` 1) | 0.3 | 0.1 | 0.2 | **0.3** | 0.2 | 0.3 | **0.1** |
    | **Population** (`author_count` 2) | 0.4 | 0.3 | 0.1 | **0.6** | 0.425 | 0.225 | **−0.2** |

    - Taking each label's mean first and then the highest would give author A an Ekman anger of 0.5, not 0.9.
    - By post, the population scores an Ekman anger of (0.9 + 0.9 + 0.3) / 3 = **0.7** and a polarity of
      (−0.7 − 0.3 + 0.1) / 3 = **−0.3**, because author A counts twice.

    *Example of the two weightings, joy.* One population: A posts 0.8, 0.6 and 0.7 (mean 0.70), B posts 0.1, and C
    posts 0.2 and 0.4 (mean 0.30). By author: (0.70 + 0.10 + 0.30) / 3 = **0.3667**. By post:
    (0.8 + 0.6 + 0.7 + 0.1 + 0.2 + 0.4) / 6 = **0.4667**, which is also (3·0.70 + 1·0.10 + 2·0.30) / 6 from the
    author rows.

    *Limits of these rules:*
    - **Comparing one Ekman group with another is not recommended without calibration.** The groups have
      different numbers of labels: joy 12, sadness 5, surprise 4, anger 3, fear 2 and disgust 1. The highest of
      many small scores is larger than one small score, so a group with more labels scores higher even in a text
      that expresses none of them. Each label is also calibrated differently: its tuned thresholds run from 0.06
      (`relief`) to 0.54 (`grief`). A group, like a label, is best compared between populations, authors or runs
      of the same models.
    - **A mean is not a share.** A mean score says how strongly, on average, the model reads an emotion in an
      author's posts, not in how many posts it appears. Posts at 0.9, 0.05, 0.05 and 0.05 average 0.26, like
      four posts at 0.26. How many posts express an emotion is presence, which is deferred.
    - **Emotion scores do not sum to 1.** Each label has its own sigmoid, so one post can score high on several
      emotions, or on none. Only the three sentiment scores sum to 1.
    - **Polarity hides neutral.** A post at negative 0.45, neutral 0.1 and positive 0.45 and a post that is
      entirely neutral both have a polarity of 0. The three sentiment scores are shown next to it for this reason.
    - **An author with one post counts as much as an author with many,** and their mean is noisier.
      `post_count` shows how many posts each mean rests on.
    - **By post, active authors dominate.** One author with hundreds of posts can set a population's post-weighted
      mean. `author_count` and `post_count`, and the authors table, show when a few authors hold most posts.
    - **The scores themselves** are research estimates of what a text expresses, never a diagnosis of its
      writer, and their quality on lab posts is unknown until the manual read ("Validation status"). Their known
      weaknesses are in "What the cards do not cover" and decision 4.

    *Changing a rule needs no new run.* Each post's probabilities are stored (decision 7), and the provenance
    fixes everything that produced them (decision 9). The rules above are applied only by #125's read query. A
    change to any of them, such as the Ekman order, polarity, weighting, a minimum number of posts or adding
    presence, is a code change in #125 and a new aggregation version. It applies to every finished run the next
    time it is read, with no inference and no new module `version`. The aggregation version tells which rules a
    number was computed with. Only a change to what is stored, such as a model, a maximum length, the
    preprocessing or the schema, needs a new run.

## Addendum: scores over time (#174)

**Provisional research decisions**, adopted on 16/12/2026 so that #174 can be built, and pending Noa ("Open
research decisions", item 7). Like decision 10, they are applied on read: a change needs a new aggregation
version, not a new run.

`GET /api/projects/{project_id}/emotions/runs/{job_id}/populations/over-time` gives, for each period and
population, every score column of `GET populations`, with `post_count` and `author_count`. `resolution` (`day`,
`week`, `month` or `year`) is required, and `from` and `to` (inclusive dates) are optional. Its download gives the same
rows as CSV or Excel, and the About sheet also states the resolution, the range and the time zone.

- **A period:** a day, a week, a month or a calendar year, in UTC. `created_at` is stored in UTC, and the
  dataset's posts-per-month chart counts UTC months (`ParquetDAO.count_posts_by_month_and_population`). A week
  starts on Monday (ISO 8601), and a year on 1 January. Each row gives the period's first day, `period_start`.
- **Who counts in a period:** the authors with at least one post in it, and no one else.
- **An author in a period:** the mean of their posts in that period, with the post values of decision 10.
- **A population in a period:** by author, the mean over its authors who count in the period, each once,
  whatever their number of posts there; by post (#234), the mean of its posts in the period. Authors without a
  population form a group of their own. This is decision 10, applied to each period's posts alone.
- **No minimum number of posts,** per author or per period. `post_count` and `author_count` show how many posts
  and authors each mean rests on.
- **Empty periods are left out.** A period in which a population has no post has no row; it is not filled with
  zeros, which would read as scores.
- **`from` and `to`** select posts by their UTC date. A range with no post gives an empty list, and `from` after
  `to` is refused.
- **Aggregation version `"2"`:** one version for the whole rule set, these rules included. The whole-run scores
  of decision 10 have not changed, but responses now state `"2"` for them too. The post weighting (#234) made it
  `"3"`, for both weightings.
- **The run's first and last post day** (#234): `GET .../runs/{job_id}/post-days` gives `first_post_day` and
  `last_post_day`, the UTC dates of the first and last post the run scored, or `null` for a run without posts. The
  results page reads them once per run and bounds its date range by them. They have their own endpoint, not a field
  of `GET populations`, so switching the weighting does not scan the posts again. The query reads only the post ids
  of the part files and the ids and times of `posts.parquet`.

*Example.* Population P has authors A and B. Weekly, joy only; Monday 7/12/2026 starts a week.

| Post | Author | Time (UTC) | Week | joy |
|---|---|---|---|---|
| a1 | A | Mon 7/12 10:00 | 7/12 | 0.8 |
| a2 | A | Sun 13/12 23:30 | 7/12 | 0.4 |
| b1 | B | Wed 9/12 12:00 | 7/12 | 0.2 |
| a3 | A | Mon 14/12 08:00 | 14/12 | 0.1 |

| Week | Author A | Author B | **P** | `post_count` | `author_count` |
|---|---|---|---|---|---|
| 7/12 | 0.6 (2 posts) | 0.2 | **0.4** | 3 | 2 |
| 14/12 | 0.1 | none | **0.1** | 1 | 1 |

- By post, P scores (0.8 + 0.4 + 0.2) / 3 = **0.4667** in the week of 7/12, because A counts twice, and **0.1**
  in the week of 14/12, as by author.
- B has no post in the week of 14/12, so P's score there is A's alone. B does not count as 0, and B's score of
  the week before is not carried forward.
- Nobody posted in the week of 21/12, so it has no row.
- a2 was posted on Monday 14/12 at 01:30 in Israel. In UTC it is Sunday, in the week of 7/12.
- With `from=2026-12-09`, the week of 7/12 holds only a2 and b1: A 0.4, B 0.2, P **0.3**, `post_count` 2. By
  post it is 0.3 too, as each author has one post there.

*Limits of these rules:*
- **An author with one post in a period** counts as much as an author with many, and their mean is noisier. The
  shorter the period, the more authors have one post in it, so a day's score moves with who happened to post.
  `author_count` shows how many authors each point rests on.
- **Who counts changes between periods.** A change from one period to the next may come from which authors
  posted, not from how they write. Per-author series, which would show this, are out of scope.
- **The time zone.** Periods are UTC ones. In Israel (UTC+2, UTC+3 in summer), a post written between midnight
  and 02:00 (03:00 in summer) local time belongs to the previous UTC day, one written that early on a Monday to
  the previous week, as a2 shows, and one written that early on 1 January to the previous year.
- **Partial periods.** A range that cuts a period, usually the first and last, keeps only the posts inside it, so
  that period rests on fewer posts and authors than a full one, as the last line of the example shows. A
  dataset's first and last periods are usually partial too, because collection starts and stops mid-period.
  This weighs most on years: `from=2026-12-01` makes 2026 a year of one month, which is not comparable with a
  full one.
- **A gap is not a zero.** A chart (#175) should show a missing period as a gap, not join the points across it
  as if it had a score.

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
- **Platform:** a Windows working set is not a Linux cgroup's count, so #124 measured it again on the server
  ("Server measurements").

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
- **Storing labels, Ekman groups or polarity:** derived values whose rules are provisional (decision 10).
  Storing them would fix those rules in `version`, and a change would need a new run.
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
  - The server smoke test measured the real `worker-heavy`, see "Server measurements", below.
- **#125:** the derivations of decision 10, with its provisional rules, `post_count`, `author_count` and the
  aggregation version. #125 does not wait for Noa: a change she asks for later is a change to its read query.
  Presence is not part of it.
- **#174:** the addendum's read endpoint and downloads, and aggregation version `"2"`. It stays open until Noa
  approves the addendum (item 7). #175 shows the scores over time on the screen.
- **#225:** the screen opens on a list of the project's emotions runs; a finished run's scores have a page of
  their own, Over time first, then Overall. A run with the same params as a queued or running one is refused
  (`409 same_run_active`), under a Postgres advisory lock per dataset so that two requests at once cannot both
  start. A sample's seed counts only when the request sets one; otherwise the server draws it. Resume is not
  checked.
- **#128:** sets the batch size and timeout from the server's own numbers. Ollama shares the CPU, so the server
  may be slower than this laptop while a questionnaire runs.
- **Out of date** (listed for Amit, not edited here):
  - `docs/current-state-and-requirements.md`: the technology table, where sentiment is "to be decided" and
    emotions are "model under evaluation", the "Emotion classification" paragraph, where the model "will be
    chosen", and the "Sentiment" paragraph, about deriving it from emotions.
  - The ADR 0005 example: it stores `ekman_<group>` columns, which decision 7 replaces with derivation on read.
  - `docs/requirements/jobs.md`, "The heavy worker cannot starve the API": it says `OMP_NUM_THREADS=6` caps the
    threads, which onnxruntime ignores (decision 2).

### Where the models are: the contract between #122 and #124

#122 writes the code that loads the models, and #124 puts them on the server. What both must keep:
- **One place, read-only.** `worker-heavy` gets the files through its own mount. It is outside `./data`, which
  every backend service mounts. The API and the light workers do not get it.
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
"#124" below, each at its own path inside the revision folder. The processor only opens files, so a run has no way
to reach the network, and it needs no Hugging Face library or environment variable. #124 filled this layout with a
download script, and mounted `MODELS_DIR` read-only into `worker-heavy`.

**Changed in #196: the feature's setup job fills the folder.** Turning emotions on runs `emotions_setup` on the heavy
queue, which downloads the pinned files over HTTPS and checks them against each repository's `SHA256SUMS`
(`emotions/model_download.py`). So the mount is now read-write, and `worker-heavy` reaches Hugging Face, but only
from the setup job; a run still opens files only. The trade-off: a bug in a run could now change the model files,
where the read-only mount made that impossible. It is accepted because `worker-heavy` already writes all lab data in
`./data`, and the API and `worker-light` still have no models folder. A changed file is caught only by the next setup,
which finds that it does not match and downloads it again; while the feature is ready, nothing checks the files
again until a pinned revision changes. A run with a damaged file fails as `emotions_model_unavailable` or gives
other scores, and the screen offers no way to check a ready feature again, so damaged files are replaced by
hand, as when Hugging Face is blocked (`infra/README.md`). The other option, a separate setup worker with the only writable mount, costs a container that idles almost
always.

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

**#124's smoke test, 15/12/2026.** Production at `6f920cd`: AMD EPYC 7702P with 8 logical CPUs available, 15 GiB
of RAM, all 13 containers running. 3,072 synthetic posts by 128 authors in two populations of 64, Hebrew and
English sentences of 116–280 characters (31–104 tokens, median 57), in 12 batches of 256.

| Measure | Result |
|---|---|
| Loading both models with no network: a container of the worker's image, `--network none`, `--memory 6g` | 10.2 s, peak RSS 3.41 GiB |
| Elapsed time from the resume request (attempt 2) to the first batch saved (`part-00000.parquet`, batch 1 of 12), initialization included: the queue, `build_processor` and the batch | 34.0 s, within the 10 minutes of ADR 0005 (decision 3) for these posts |
| Median interval between completed batches, without the first batch and the stop | 26 s for 256 posts: 9.85 posts/s |
| Peak memory of the `worker-heavy` cgroup (`memory.peak`), attempts 2 and 3 | 3.39 GiB in both (3,643,015,168 and 3,638,935,552 bytes), 2.6 GiB under the 6 GiB limit |
| Peak resident memory of the worker process (`VmHWM`), attempt 2 | 3.44 GiB |
| OOM events | none |

- **Stop and resume:** `worker-heavy` was stopped during attempt 2, with 10 of the 12 batches saved. The job
  turned `interrupted` by itself, was resumed through the API as attempt 3, and succeeded. The batch files and
  `metadata.json` whose checksums were taken before the stop were unchanged.
- **Output:** the CSV has 3,072 rows, 34 columns and no repeated post ID. All 95,232 scores are finite and in
  [0, 1], each post's sentiment probabilities sum to 1 within 0.001, and each author has one population.
- **What it shows:** the operation of the module on the server: offline loading, memory under the limit, a stop
  and a resume, and a complete output. It says nothing about how good the scores are ("Validation status").
- **What it does not show:** speed on other posts. These were short: on the laptop, posts cut at the maximum
  length took six times as long per batch. Nor speed with a questionnaire sharing the CPU. The 9.85 posts/s is
  not comparable with the laptop's 6.0–7.1, which ran longer posts on another CPU. #128 measures a full run.

## Open research decisions (Noa)

None of these blocks #122–#125 or #174. #125 is built with the provisional rules of decision 10, and #174 with
those of the addendum on scores over time. Items 1–3 and 7 ask Noa to confirm or change those rules, and items
4–6 are still open. A change to any of them needs no new run (decision
10, "Changing a rule needs no new run").

*To confirm (provisional in decision 10):*

1. **Ekman score of a post, an author and a population.**
   - *Provisional:* the highest label in each post, then the mean over the author's posts, then the mean over
     authors.
   - *Alternatives:* each label's mean over the posts and then the highest (0.5 instead of 0.9 for author A in
     the example), or another rule for a post, such as `1 − Π(1 − score)` over the group's labels.
   - Also: whether `neutral` is shown next to the six groups, as it is now.
2. **Polarity.**
   - *Provisional:* `positive − negative`, from −1 to 1, next to the three sentiment scores.
   - *Alternative:* the three sentiment scores alone.
3. **Author and population means.**
   - *Provisional:* the arithmetic mean over an author's posts, then over a population's authors, each author
     counting once, with no minimum number of posts.
   - *Open:* whether authors with very few posts are left out, and from how many posts an author counts.
   - *Weighting:* Noa asked for both (#234). Author-weighted stays the default; post-weighted is chosen on the
     results page. Other rules, such as a minimum number of posts per author, are still open.

*Still open, not part of #125:*

4. **Presence of an emotion.** Deferred: #125 shows mean scores only. When it is decided, it is added on read
   from the stored scores.
   - *In a post:* its score reaches the label's threshold in `thresholds.json` (tuned on English Reddit), or a
     single 0.5.
   - *For an author:* the share of the author's posts where it is present, or a yes/no (in at least one post, or
     when the mean score reaches the threshold).
   - *For a population:* the mean of its authors' shares, or the share of its authors with a "yes".
   - *For an Ekman group,* which has no threshold of its own: present when any of its labels is, or not defined.
   - It depends most on item 6: the thresholds were tuned on English Reddit, and range from 0.06 to 0.54.
5. **Default emotions on the screen:** the open question in `docs/team-guide.md` about which emotions to
   measure.
6. **Quality:** whether the scores are good enough for population-level research, in Hebrew and in English, and
   how many real posts are cut at each model's maximum length (decision 4). This needs the manual read of lab
   posts, which has not been done yet ("Validation status").

*To confirm (provisional in "Addendum: scores over time"):*

7. **Scores over time.**
   - *Provisional:* periods of a UTC day, a week from Monday, a month or a calendar year. In each period, the authors with a post
     in it, each counted once with the mean of their posts in it. No minimum number of posts. A period without a
     post is left out, not filled with zeros.
   - *Alternatives:* a minimum number of posts per author, or of authors per period; weeks from Sunday; days and
     weeks in Asia/Jerusalem time. Weighting by posts inside a period is supported since #234 (item 3).

## Out of scope

- The module itself (#122, #123), the model cache (#124), aggregation and downloads (#125), and the screen
  (#127).
- A screen for scores over time (#175), and per-author series over time. The API and downloads of population
  scores over time are in "Addendum: scores over time" (#174).
- Retrying a failed post.
- A GPU.
