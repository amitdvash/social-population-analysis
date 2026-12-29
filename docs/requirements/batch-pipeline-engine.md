# Requirements: shared batch pipeline engine

Decisions in the [`adr`](../adr/batch-pipeline-engine.md); class diagram in
[`diagrams`](../diagrams/batch-pipeline-engine.md).

## User stories

**As an analysis-module developer**, I want to supply only what to do with one batch, so that reading,
ordering, skipping and saving are written once for every module.

**Given** a source of batches and a processor that returns one `BatchResult` per batch
**When** I call `run_pipeline(batches, process, store)`
**Then** each batch is processed once, in the source's order, each result is passed to `store.save`,
and I get back `RunSummary(processed, skipped)`.

**Given** a store that already reports some batch indexes as complete
**When** I run the pipeline again over the same batches
**Then** those batches are counted as skipped and the processor is not called for them.

**As the questionnaire module's developer**, I want batches made of whole authors, so that I can analyze
each author from all of their posts.

**Given** a dataset and `AuthorBatchSource(dao, authors_per_batch)`
**When** I iterate its batches
**Then** every author with posts appears in exactly one `Batch`, with all of their posts, under index
`author_seq // authors_per_batch`.

**Given** a processor that returns a result for a different batch index
**When** the pipeline receives it
**Then** it raises `ValueError`, and that result is not saved.

## Functional requirements

| ID | Requirement | Issue |
|---|---|---|
| FR-1 | `Batch(index, table)`: strict int index ≥ 0, `pa.Table`, frozen | #9 |
| FR-2 | `TextRecord(post_id, author_id, text)`, frozen | #9 |
| FR-3 | `PostBatchSource.iter_batches()` yields `Batch` lazily, keeping the DAO's order, index and table object | #10 |
| FR-4 | DAO errors propagate through the source unchanged | #10 |
| FR-5 | By default, `run_pipeline` pulls, processes and saves one batch at a time, in order. With `max_in_flight` above 1, results are saved in the order they finish | #11, #238 |
| FR-6 | Batches the store reports complete are skipped before processing | #11 |
| FR-7 | A result whose index differs from its batch raises `ValueError` before saving | #11 |
| FR-8 | Source, processor and store errors propagate. Saved results remain, and a rerun with the same store skips them | #11 |
| FR-9 | Returns `RunSummary(processed, skipped)`: strict ints ≥ 0, zero for an empty source | #11 |
| FR-15 | `AuthorBatchSource.iter_batches()` yields whole authors, never split across batches, with `index = author_seq // authors_per_batch` regardless of DAO chunking, in one streaming scan. A group with no posts yields no batch | #21 |
| FR-18 | `AuthorBatchSource` rejects `authors_per_batch ≤ 0` and a stream not ordered by `author_seq` with `ValueError`. DAO errors propagate, and the group being collected is not yielded | #21 |

## Inputs, outputs and parameters

- **Input rows:** what `ParquetDAO.iter_post_batches()` returns, ordered by `post_seq`.
- **`batch_size`:** owned by `ParquetDAO`, default 1000, must be > 0.
- **`authors_per_batch`:** owned by `AuthorBatchSource`, must be > 0. An AUTHOR batch holds every post of
  up to `authors_per_batch` authors, so its row count is not capped.
- **Output:** one `BatchResult(index, table)` per processed batch, and a `RunSummary` counting batches.

## Error cases

| Case | Behavior |
|---|---|
| The source or DAO raises | Propagates; no summary |
| The processor raises | No new batch starts, results of batches already in flight are saved (#241), then it propagates; earlier results stay saved |
| A callback raises | A `RunStoppingError` is handled like a processor's error (#238). Any other propagates at once, and the batches in flight are abandoned |
| The store's `save` raises | Propagates |
| A result's index doesn't match its batch | `ValueError`, nothing saved |
| An invalid `Batch`, `BatchResult` or `RunSummary` field | Pydantic `ValidationError` |
| An empty source | `RunSummary(processed=0, skipped=0)` |
| `authors_per_batch ≤ 0` | `ValueError` from `AuthorBatchSource` |
| The DAO stream is not ordered by `author_seq` | `ValueError` when the lower group arrives; earlier batches may already be saved |
| The DAO raises while an author group is being collected | Propagates; that partial group is not yielded |

## Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 | Lazy, sequential iteration, with no `list()` over the source and, by default, no parallelism. `max_in_flight` is a function, asked before each new batch, that returns how many may be processed at once (#241, #238); none is read before it can start |
| NFR-2 | Memory of about the batches in flight, one by default (a design goal: one prolific author makes one large AUTHOR batch) |
| NFR-3 | No Pydantic object per row inside the engine; a batch is one Arrow table |
| NFR-4 | Completed batches cost no processing (for example, no LLM calls) |
| NFR-5 | Engine tests use fakes, with no DuckDB or file I/O, except one test of `AuthorBatchSource` against the real DAO on the sample dataset |

## Out of scope

A persistent result store and resume across processes, the runner that wires a source, processor and
store, a `BatchSource` Protocol, retries and isolation, the failure threshold, progress, cancellation,
jobs, API endpoints and permissions. The engine does not modify `ParquetDAO` or the uploaded data.
