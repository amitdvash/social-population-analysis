# Requirements: shared batch pipeline engine

Companion to [`adr`](../adr/batch-pipeline-engine.md) (the decisions) and
[`diagrams`](../diagrams/batch-pipeline-engine.md) (class, sequence and activity). User stories in
Given/When/Then, per `docs/team-guide.md`'s requirements-doc template.

**Status legend.**
- **Implemented:** in code and tests on `feature/10-parquet-batch-source` (Issues #9–#11). It is not yet
  merged to `main`, because it depends on PR #5 and PR #15.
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
assumes batch index k holds the same rows on every run, which is not guaranteed (R1).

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
| FR-10 | A persistent `ResultStore`: one Parquet part file per batch, written to a temp name and then renamed, so an existing file means complete | #12 | Draft / Planned | Draft, from the team guide's "שמירת תוצאות והתאוששות" (saving results and recovery) section. To confirm against #12. |
| FR-11 | Resume across processes: a new run skips batches whose part file exists | #12 | Draft / Planned | Draft. To confirm against #12. Depends on R1. |
| FR-12 | Run-compatibility metadata (dataset identity, `batch_size`, processor version) is stored with the results, and resume is refused on a mismatch | #12 | Draft / Planned (proposed) | Draft proposal, not yet in #12. To confirm. |
| FR-13 | An end-to-end CLI runs one processor over the sample dataset and writes results | #13 | Draft / Planned | Draft, from the issue title only. To confirm against #13. |
| FR-14 | The questionnaire component can run through the engine | — | Open | ADR O1: an interface mismatch, and no approach chosen |
| FR-15 | Author grouping (`group_by`): one author's posts are never split across units | — | Open | ADR O1 |
| FR-16 | Retries with backoff, unit-by-unit isolation, and a failure threshold (5% in the team guide) | — | Open | ADR O3 |
| FR-17 | Progress, cancellation and `Job` status | — | Open | ADR O4 |

## Non-functional requirements

| ID | Requirement | Status | Notes |
|---|---|---|---|
| NFR-1 | Lazy, sequential iteration, with no `list()` over the source and no parallelism | Implemented | FR-5 tests |
| NFR-2 | Memory bounded to about one batch at a time | Design goal; lazy iteration implemented | Not guaranteed. The source, processor and store must not accumulate data. |
| NFR-3 | No Pydantic object per row inside the engine; a batch is one Arrow table | Implemented | `backend/AGENTS.md` |
| NFR-4 | Completed batches cost no processing (for example, no LLM calls) | Implemented against the store contract | The skip check runs before `process` |
| NFR-5 | Engine tests use fakes, with no DuckDB or file I/O | Implemented | `tests/shared/test_batch_source.py`, `tests/shared/test_pipeline.py` |
| NFR-6 | No partially written result files after a crash | Draft / Planned (#12) | Atomic rename |
| NFR-7 | Runtime and LLM cost targets per run | Open | Not yet defined |

## Inputs, outputs and parameters

- **Input rows:** what `ParquetDAO.iter_post_batches()` returns: `post_seq, post_id, author_id,
  author_seq, text, created_at, lang, metadata`, ordered by `post_seq`.
- **`batch_size`:** owned by `ParquetDAO`, default 1000, must be > 0 (otherwise `ValueError`). Batches
  hold *at most* `batch_size` rows. They are not always exactly that size (R1).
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
| Transient errors (API timeout, rate limit) | Retry with backoff | Open (FR-16) |
| Resume with a different `batch_size` or dataset | Refuse to resume | Draft / Planned (FR-12) |

## Reproducibility

- **Implemented:** given the same source, batches are processed in the same order with the same
  indexes.
- **Draft / Planned:** FR-12 metadata, so a result can be traced to the dataset, `batch_size` and
  processor version that produced it.
- Tamara's `AuthorEstimate` (branch #16) already carries `questionnaire_version` and `prompt_version`.
  How those reach the stored results depends on O1.

## Dependencies

- **PR #5 (Omri):** `ParquetDAO` and the pyarrow mypy override. Unmerged; merged into this branch locally.
- **PR #15 (#9 types):** unmerged.
- **Branch #16 (Tamara):** the questionnaire component and `clients/llm`. It is built on #9 only and
  not integrated with #10 or #11.
- **#12, then #13:** #13 needs the store from #12.

## Risks

- **R1, stable batch indexes.** Resume matches results to batches by index. The DAO caps batch size
  but does not fix it: on large ordered reads DuckDB yields short batches mid-stream, so streamed index
  k ≠ `read_post_batch(k)`. A local probe (duckdb 2.0.0, 250k rows, 8 runs) gave the same layout every
  time, but nothing guarantees it across versions, thread counts or memory limits. The fix belongs to
  the DAO (exact chunking). Until then, resume correctness is an assumption, as stated in
  `run_pipeline`'s docstring.
- **R2, checkpoint compatibility.** Without FR-12, resuming after a change to `batch_size`, the dataset or
  the processor version silently skips or mixes results.
- **R3, analysis-adapter integration.** The questionnaire component works per author, rescans the whole
  dataset for each author, and returns Pydantic objects rather than Arrow. Fixed-size batches can
  also split one author's posts across two batches (ADR O1).
- **R4, resume still reads skipped batches** from Parquet. That costs I/O but no processing (ADR O5).
- **R5, `pa.Table` is an `Any` type for mypy**, so only Pydantic's runtime check catches a wrong table type.
- **R6, merge order** of PRs #5, #15 and #16 into `main`.

## Out of scope

Author grouping, retries and isolation, the failure threshold, progress, cancellation, jobs,
API endpoints and permissions. All of these are Open or belong to later sprints. The engine does not
modify `ParquetDAO` or the uploaded data.
