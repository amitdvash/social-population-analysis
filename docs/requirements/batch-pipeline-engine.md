# Requirements: shared batch pipeline engine

Companion to [`adr`](../adr/batch-pipeline-engine.md) (the decisions) and
[`diagrams`](../diagrams/batch-pipeline-engine.md) (class, sequence and activity). User stories in
Given/When/Then, per `docs/team-guide.md`'s requirements-doc template.

**Status legend.**
- **Implemented:** in code and tests on `feature/10-parquet-batch-source` (Issues #9–#11 and #21). It is not yet
  merged to `main`. `ParquetDAO` (PR #5) is already in `main` and merged into this branch. The shared
  types (#9) are not in `main` yet; they reach it through PR #15 or this branch.
- **Proposed:** supported by existing code or suggested for integration, but not integrated or decided.
- **Draft / Planned:** assigned to #12 or #13. The wording is a draft until it is checked against that
  Issue's acceptance criteria.
- **Open:** not decided, or not assigned to an Issue.

**As an analysis-module developer**, I want to supply only what to do with one batch, so that reading,
ordering, skipping and saving are written once for every module.

**Given** a source of batches and a processor that returns one `BatchResult` per batch
**When** I call `run_pipeline(batches, process, store)`
**Then** each batch is processed once, in the source's order, each result is passed to `store.save`,
and I get back `RunSummary(processed, skipped)`.

**Given** a store that already reports some batch indexes as complete
**When** I run the pipeline again over the same batches
**Then** those batches are counted as skipped and the processor is not called for them.
*Limits:* this is implemented against the `ResultStore` contract and tested with an in-memory store.
Resume after a process crash needs a persistent store (#12, Draft / Planned). Correct skipping also
assumes batch index k holds the same rows on every run. For POST batches the current DAO does not
guarantee that (R1). For AUTHOR batches it holds for the same dataset and configuration.

**As the questionnaire module's developer**, I want batches made of whole authors, so that I can analyze
each author from all of their posts.

**Given** a dataset and `AuthorBatchSource(dao, authors_per_batch)`
**When** I iterate its batches
**Then** every author with posts appears in exactly one `Batch`, with all of their posts, under index
`author_seq // authors_per_batch`, and a second iteration over the same dataset gives the same batches.
*Limits:* these are stable batch boundaries, not persistent resume. Resume after a process restart needs
the persistent store (#12, Draft / Planned). A batch's size is not capped (R7). The stream is
validated incrementally, so an ordering or `author_seq` error in a later chunk is raised after earlier
batches may already have been processed and saved.

**Given** a dataset and `AuthorBatchSource(dao, authors_per_batch=1)` (the *proposed* configuration
for the questionnaire integration with Tamara, not yet integrated and not a final team decision)
**When** I iterate its batches
**Then** each `Batch` holds all posts of exactly one author, `Batch.index == author_seq`, and authors
without posts produce no batch.

**Given** a processor that returns a result for a different batch index
**When** the pipeline receives it
**Then** it raises `ValueError`, and that result is not saved.

## Functional requirements

| ID | Requirement | Issue | Status | Acceptance criteria / evidence |
|---|---|---|---|---|
| FR-1 | `Batch(index, table)`: strict int index ≥ 0, `pa.Table`, frozen | #9 | Implemented | `test_batch_*` in `tests/shared/test_types.py` |
| FR-2 | `TextRecord(post_id, author_id, text)`, frozen | #9 | Implemented | `test_text_record_*` |
| FR-3 | `ParquetBatchSource.iter_batches()` yields `Batch` lazily, keeping the DAO's order, index and table object | #10 | Implemented | `test_iter_batches_preserves_order_indexes_and_tables`, `test_iter_batches_is_lazy`, `test_iter_batches_on_empty_stream_yields_nothing` |
| FR-4 | DAO errors propagate through the source unchanged | #10 | Implemented | `test_iter_batches_propagates_dao_errors` |
| FR-5 | `run_pipeline` pulls, processes and saves one batch at a time, in order | #11 | Implemented | `test_run_pipeline_processes_every_batch_in_order`, `test_run_pipeline_is_sequential_and_lazy` |
| FR-6 | Batches the store reports complete are skipped before processing | #11 | Implemented | `test_run_pipeline_skips_completed_batches` |
| FR-7 | A result whose index differs from its batch raises `ValueError` before saving | #11 | Implemented | `test_run_pipeline_rejects_a_result_for_another_batch` |
| FR-8 | Source, processor and store errors propagate. Saved results remain, and a rerun with the same store skips them | #11 | Implemented (in-memory store only) | `test_run_pipeline_propagates_source_errors`, `…_store_errors`, `test_run_pipeline_resumes_after_a_failure` |
| FR-9 | Returns `RunSummary(processed, skipped)`: strict ints ≥ 0, zero for an empty source | #11 | Implemented | `test_run_summary_*`, `test_run_pipeline_on_empty_source_returns_zero_summary` |
| FR-10 | A persistent `ResultStore`: one Parquet part file per batch, written to a temp name and then renamed, so an existing file means complete | #12 | Draft / Planned | Draft, from the team guide's "שמירת תוצאות והתאוששות" (saving results and recovery) section. One file per batch is a proposal, not a decision. With `authors_per_batch=1`, a large dataset gives one file per author, many small files: a design consideration for #12. To confirm against #12. |
| FR-11 | Resume across processes: a new run skips batches whose part file exists | #12 | Draft / Planned | Draft. To confirm against #12. Depends on R1. |
| FR-12 | Run-compatibility metadata (dataset identity, batch strategy (POST or AUTHOR) with its size (`batch_size` or `authors_per_batch`), processor version) is stored with the results, and resume is refused on a mismatch | #12 | Draft / Planned (proposed) | Draft proposal, not yet in #12. To confirm. |
| FR-13 | An end-to-end CLI runs one processor over the sample dataset and writes results | #13 | Draft / Planned | Draft, from the issue title only. To confirm against #13. |
| FR-14 | The questionnaire component can run through the engine | — | Open | Source side: FR-15 (#21), with the proposed configuration `AuthorBatchSource(dao, authors_per_batch=1)` (one author per batch, `index == author_seq`). Processor adapter: ADR O1 |
| FR-15 | `AuthorBatchSource.iter_batches()` yields whole authors, never split across batches, with `index = author_seq // authors_per_batch` (any positive `authors_per_batch`) regardless of DAO chunking, in one streaming scan of `iter_post_batches()`. A group is yielded when a new group appears or the stream ends. A group with no posts yields no batch | #21 | Implemented | `test_author_batches_group_authors_by_seq_range`, `test_author_spanning_chunks_stays_in_one_batch`, `test_author_batches_do_not_depend_on_chunking`, `test_authors_without_posts_leave_gaps_not_empty_batches`, `test_author_batches_keep_columns_and_row_order`, `test_author_batches_are_lazy`, `test_author_batches_on_empty_stream_yield_nothing`, `test_author_batch_index_is_exact_for_large_author_seqs`, `test_author_batches_from_real_dataset`; with `run_pipeline` (gapped indexes, a completed batch skipped): `test_run_pipeline_consumes_author_batches_with_gaps_and_skips_completed` |
| FR-16 | Retries with backoff, unit-by-unit isolation, and a failure threshold (5% in the team guide) | — | Open | ADR O3 |
| FR-17 | Progress, cancellation and `Job` status | — | Open | ADR O4 |
| FR-18 | `AuthorBatchSource` rejects `authors_per_batch ≤ 0` (in the constructor), and a null or negative `author_seq` or a stream not ordered by `author_seq` (incrementally, when the offending chunk arrives) with `ValueError`. DAO errors propagate, and the group being collected is not yielded | #21 | Implemented | `test_author_batch_source_rejects_non_positive_authors_per_batch`, `test_author_batches_reject_a_null_author_seq`, `test_author_batches_reject_a_negative_author_seq`, `test_author_batches_reject_a_stream_that_goes_backwards`, `test_author_batches_propagate_dao_errors_without_a_partial_group` |

## Non-functional requirements

| ID | Requirement | Status | Notes |
|---|---|---|---|
| NFR-1 | Lazy, sequential iteration, with no `list()` over the source and no parallelism | Implemented | FR-5 tests |
| NFR-2 | Memory bounded to about one batch at a time | Design goal; lazy iteration implemented | Not guaranteed. The source, processor and store must not accumulate data. `AuthorBatchSource` holds one author group plus one DAO chunk, so its peak is about `authors_per_batch` × the largest author's posts. Not strictly bounded: one prolific author makes one very large batch (R7). |
| NFR-3 | No Pydantic object per row inside the engine; a batch is one Arrow table | Implemented | `backend/AGENTS.md` |
| NFR-4 | Completed batches cost no processing (for example, no LLM calls) | Implemented against the store contract | The skip check runs before `process` |
| NFR-5 | Engine tests use fakes, with no DuckDB or file I/O, except one compatibility test of `AuthorBatchSource` against the real DAO on the sample dataset | Implemented | `tests/shared/test_batch_source.py`, `tests/shared/test_pipeline.py`; the exception is `test_author_batches_from_real_dataset` |
| NFR-6 | No partially written result files after a crash | Draft / Planned (#12) | Atomic rename |
| NFR-7 | Runtime and LLM cost targets per run | Open | Not yet defined |

## Inputs, outputs and parameters

- **Input rows:** what `ParquetDAO.iter_post_batches()` returns: `post_seq, post_id, author_id,
  author_seq, text, created_at, lang, metadata`, ordered by `post_seq`.
- **`batch_size`:** owned by `ParquetDAO`, default 1000, must be > 0 (otherwise `ValueError`). Batches
  hold *at most* `batch_size` rows. They are not always exactly that size (R1).
- **`authors_per_batch`:** owned by `AuthorBatchSource`, must be > 0 (otherwise `ValueError`). An AUTHOR
  batch holds every post of up to `authors_per_batch` authors, so its row count is not capped (R7).
- **Output:** one `BatchResult(index, table)` per processed batch. The result-table schema is Open,
  per module (ADR O6). The run returns a `RunSummary` counting batches.

## Error cases

| Case | Behavior | Status |
|---|---|---|
| The source or DAO raises | Propagates; no summary | Implemented |
| The processor raises | Propagates; earlier results stay saved | Implemented |
| The store's `save` raises | Propagates | Implemented |
| A result's index doesn't match its batch | `ValueError`, nothing saved | Implemented |
| An invalid `Batch`, `BatchResult` or `RunSummary` field | Pydantic `ValidationError` | Implemented |
| An empty source | `RunSummary(processed=0, skipped=0)` | Implemented |
| `authors_per_batch ≤ 0` | `ValueError` from `AuthorBatchSource` | Implemented (FR-18) |
| A null or negative `author_seq` in the stream | `ValueError` from `AuthorBatchSource`, instead of dropping or misgrouping rows | Implemented (FR-18) |
| The DAO stream is not ordered by `author_seq` | `ValueError` from `AuthorBatchSource`, instead of a repeated index. Detected only when the lower group arrives; earlier batches may already be processed and saved | Implemented (FR-18) |
| The DAO raises while an author group is being collected | Propagates; that partial group is not yielded | Implemented (FR-18) |
| Transient errors (API timeout, rate limit) | Retry with backoff | Open (FR-16) |
| Resume with a different strategy, batch size or dataset | Refuse to resume | Draft / Planned (FR-12) |

## Reproducibility

- **Implemented:** given the same source, batches are processed in the same order with the same
  indexes.
- **Implemented (#21):** for the same dataset and `authors_per_batch`, `AuthorBatchSource` yields the
  same batches (the same index and the same rows), whatever the DAO's chunking. These are stable
  boundaries only. Persistent resume across processes is Draft / Planned (#12).
- **Not guaranteed (R1):** for `ParquetBatchSource`, the current DAO's chunk boundaries can differ
  between runs, so POST indexes are not reliably reproducible until PR #25 (or another DAO fix) is
  integrated and verified.
- **Draft / Planned:** FR-12 metadata, so a result can be traced to the dataset, the batch strategy
  with its size (`batch_size` or `authors_per_batch`) and the processor version that produced it.
- Tamara's `AuthorEstimate` (branch #16) already carries `questionnaire_version` and `prompt_version`.
  How those reach the stored results depends on O1.

## Dependencies

- **PR #5 (Omri):** `ParquetDAO` and the pyarrow mypy override. Merged into `main`, and `main` is
  merged into this branch.
- **PR #15 (#9 types):** `shared/types.py` is not in `main` yet; this branch carries it too.
- **PR #25 (Omri, `fix/22-stable-post-batch-indexes-resubmit`):** proposes the DAO fix for R1
  (re-slicing the stream to exact `batch_size` chunks). Not integrated into this branch. An earlier
  attempt (#23) was merged and then reverted (#24).
- **Branch #16 (Tamara):** the questionnaire component and `clients/llm`. It is built on #9 only and
  not integrated with #10 or #11.
- **#12, then #13:** #13 needs the store from #12.

## Risks

- **R1, stable batch indexes.** Resume matches results to batches by index. The DAO caps batch size
  but does not fix it: on large ordered reads DuckDB yields short batches mid-stream, so streamed index
  k ≠ `read_post_batch(k)`. A local probe (duckdb 2.0.0, 250k rows, 8 runs) gave the same layout every
  time, but nothing guarantees it across versions, thread counts or memory limits. This is a known
  issue in the current DAO. The fix belongs to the DAO (exact chunking): PR #25 proposes it, and it is
  not integrated. Until it is integrated and verified, index-based resume of POST batches must not be
  treated as reliable, as stated in `run_pipeline`'s docstring. R1 applies to POST batches (`ParquetBatchSource`) only: `AuthorBatchSource`
  derives its indexes from `author_seq` and does not depend on the DAO's chunking.
- **R2, checkpoint compatibility.** Without FR-12, resuming after a change to `batch_size`, the dataset or
  the processor version silently skips or mixes results.
- **R3, analysis-adapter integration.** The questionnaire component works per author, rescans the whole
  dataset for each author, and returns Pydantic objects rather than Arrow (ADR O1). Authors split
  across fixed-size batches are no longer a problem: `AuthorBatchSource` (#21) keeps each author whole.
- **R4, resume still reads skipped batches** from Parquet. That costs I/O but no processing (ADR O5).
- **R5, `pa.Table` is an `Any` type for mypy**, so only Pydantic's runtime check catches a wrong table type.
- **R6, merge order** of this branch, PR #15, PR #25 and branch #16 into `main`.
- **R7, large AUTHOR batches.** An AUTHOR batch holds every post of its authors, so one very prolific
  author (for example a bot) makes one large batch, even with `authors_per_batch=1`. There is no cap;
  the caller chooses `authors_per_batch`.
- **R8, many small result files.** With the proposed `authors_per_batch=1` and the proposed one file
  per batch (FR-10), a large dataset produces one result file per author. A consideration for #12,
  not decided here.
- **R9, non-atomic runs.** Validation of the AUTHOR stream and all errors are incremental: a failure
  in a later batch leaves earlier results saved. A rerun skips them only with a store that keeps them
  (#12) and stable indexes.

## Out of scope

Choosing a source in the runner and a `BatchSource` Protocol (#13), retries and isolation, the failure
threshold, progress, cancellation, jobs, API endpoints and permissions. All of these are Open or belong to later sprints. The engine does not
modify `ParquetDAO` or the uploaded data.
