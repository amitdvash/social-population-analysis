# Diagrams: shared batch pipeline engine

Companion to [`adr`](../adr/batch-pipeline-engine.md) (the decisions) and
[`requirements`](../requirements/batch-pipeline-engine.md) (what is implemented, planned or open).

**Legend.**

| Mark | Meaning |
|---|---|
| no status mark, or `implemented` | **Implemented** on `feature/10-parquet-batch-source` (#9–#11 and #21). `ParquetDAO` comes from Omri's PR #5, which is already in `main`. |
| `<<planned>>` | **Planned** in #12 or #13. It does not exist yet. |
| `<<proposed>>` | **Proposed**: supported by existing code or suggested for integration, but not integrated or decided. |
| `<<open>>`, or dashed lines in flowcharts | **Open**: not implemented, and no agreed design. |

## 1. Class diagrams

### 1a. Shared data types (implemented, #9 and #11)

```mermaid
classDiagram
    direction TB
    class Batch {
        +index: int
        +table: pa.Table
    }
    class BatchResult {
        +index: int
        +table: pa.Table
    }
    class RunSummary {
        +processed: int
        +skipped: int
    }
    class TextRecord {
        +post_id: str
        +author_id: str
        +text: str
    }
```

All four are frozen Pydantic models. The `index`, `processed` and `skipped` fields are strict ints
that must be ≥ 0. `Batch` and `TextRecord` come from #9; `BatchResult` and `RunSummary` come from #11.

### 1b. Engine components (implemented, #10, #11 and #21)

```mermaid
classDiagram
    direction TB
    class ParquetDAO {
        +iter_post_batches() Iterator
    }
    class ParquetBatchSource {
        +iter_batches() Iterator~Batch~
    }
    class AuthorBatchSource {
        -authors_per_batch: int
        +iter_batches() Iterator~Batch~
    }
    class Batch {
        +index: int
        +table: pa.Table
    }
    class run_pipeline {
        <<function>>
        +run_pipeline(batches: Iterable~Batch~, process, store) RunSummary
    }
    class Processor {
        <<type alias>>
        Batch to BatchResult
    }
    class ResultStore {
        <<Protocol>>
        +is_complete(index) bool
        +save(result) None
    }
    ParquetBatchSource --> ParquetDAO : wraps chunks
    AuthorBatchSource --> ParquetDAO : regroups chunks
    ParquetBatchSource ..> Batch : yields
    AuthorBatchSource ..> Batch : yields
    run_pipeline ..> Batch : consumes Iterable
    run_pipeline ..> Processor : calls
    run_pipeline ..> ResultStore : uses
```

`ParquetDAO.iter_post_batches()` yields `(batch_index, pa.Table)` pairs. Only `iter_post_batches()`
is shown, because it is the only DAO method the engine calls. `run_pipeline` depends on neither
concrete source: it consumes any `Iterable[Batch]`. Both sources read that one DAO stream and yield
the same `Batch` contract:

```mermaid
flowchart LR
    D["ParquetDAO.iter_post_batches()<br/>(batch_index, pa.Table), ORDER BY post_seq"]
    D --> P["ParquetBatchSource<br/>POST: one chunk = one Batch<br/>index = DAO chunk index"]
    D --> A["AuthorBatchSource<br/>AUTHOR: regroup whole authors<br/>index = author_seq // authors_per_batch"]
    P --> B[["Batch(index, table)"]]
    A --> B
    B --> R["run_pipeline(Iterable of Batch)"]
```

| Source | Strategy | `Batch.index` | Same batches on every run? |
|---|---|---|---|
| `ParquetBatchSource(dao)` | POST: the DAO's chunks of at most `batch_size` posts | the DAO's chunk index | Not guaranteed by the current DAO (known issue, ADR O2, requirements R1). PR #25 proposes the fix and is not integrated |
| `AuthorBatchSource(dao, authors_per_batch)` | AUTHOR: whole authors, never split across batches; any positive `authors_per_batch` | `author_seq // authors_per_batch` | Yes, for the same dataset and `authors_per_batch`, whatever the DAO's chunking |
| `AuthorBatchSource(dao, authors_per_batch=1)` `<<proposed>>` | AUTHOR, one author per batch: the proposed configuration for the questionnaire integration (not integrated) | `author_seq` | Same as the row above |

Authors with no posts produce no batch, so AUTHOR indexes can have gaps. An AUTHOR batch holds every
post of its authors, so memory is not bounded: one prolific author makes one large batch.

Stable AUTHOR batch boundaries are not persistent resume. They make index-based resume *correct*,
but resuming after a process restart needs the persistent store, which is planned in #12.

`run_pipeline` accepts any `Iterable[Batch]` and does not know which source it is given. Choosing a
source belongs to the planned runner (#13), not to `run_pipeline`. There is no `BatchSource` Protocol.

The `ResultStore` Protocol and the `Processor` alias are implemented contracts. Today only test fakes
implement them.

### 1c. Planned and open extensions

```mermaid
classDiagram
    direction TB
    class ResultStore {
        <<Protocol, implemented>>
    }
    class Processor {
        <<type alias, implemented>>
    }
    class ParquetResultStore {
        <<planned>>
        one part file per batch
    }
    class RunCommand {
        <<planned>>
        end-to-end CLI
    }
    class QuestionnaireProcessor {
        <<open>>
        adapter, design open
        proposed input: AuthorBatchSource with authors_per_batch=1
    }
    class estimate_author {
        <<function>>
        per author, returns AuthorEstimate
    }
    ParquetResultStore ..|> ResultStore
    QuestionnaireProcessor ..|> Processor
    QuestionnaireProcessor ..> estimate_author : would adapt
    RunCommand ..> ParquetResultStore : uses
```

| Component | Status | Issue / owner |
|---|---|---|
| `ResultStore` Protocol, `Processor` alias | Implemented | #11 |
| `ParquetResultStore`, the persistent store | Planned (draft). One part file per batch is a proposal, not a decision; with `authors_per_batch=1` it means many small files, a consideration for #12 | #12 |
| `RunCommand` | Planned (draft); will choose the source (POST or AUTHOR) | #13 |
| `QuestionnaireProcessor` | Open. The source side is available (`AuthorBatchSource`, #21); the adapter is still open | ADR O1 |
| `estimate_author` | Implemented on Tamara's branch #16; not integrated | Tamara |

`estimate_author` works per author and returns a Pydantic `AuthorEstimate`, not a `BatchResult`, so
it does not fit `Processor` as it is. `AuthorBatchSource` (#21) already delivers batches of whole
authors. The proposed configuration is `AuthorBatchSource(dao, authors_per_batch=1)`, so that one
`Batch` is one author and `Batch.index == author_seq`. How to turn `estimate_author` into a `Processor`
over those batches is still Open decision O1 in the ADR.

## 2. Sequence diagrams

### 2a. One run (implemented flow)

```mermaid
sequenceDiagram
    participant C as Caller
    participant S as batches (Iterable of Batch)
    participant P as run_pipeline
    participant F as Processor
    participant R as ResultStore

    C->>P: run_pipeline(batches, process, store)
    loop each batch, one at a time
        P->>S: next()
        S-->>P: Batch
        P->>R: is_complete(batch.index)
        alt complete
            R-->>P: true
            Note over P: skipped += 1, process not called
        else not complete
            R-->>P: false
            P->>F: process(batch)
            F-->>P: BatchResult
            alt result.index != batch.index
                P--xC: ValueError, result not saved
            else index matches
                P->>R: save(result)
                Note over P: processed += 1
            end
        end
    end
    P-->>C: RunSummary(processed, skipped)
```

*Caller* is a test today; a runner is planned in #13. *batches* is any `Iterable[Batch]`;
`run_pipeline` does not know which source made it. Today it is `ParquetBatchSource` or
`AuthorBatchSource` (both read from `ParquetDAO` lazily) or a test list. *Processor* and *ResultStore*
are only test fakes today. A persistent store is planned in #12.

### 2b. Failure, then rerun (implemented against an in-memory store)

```mermaid
sequenceDiagram
    participant C as Caller
    participant P as run_pipeline
    participant F as Processor
    participant R as ResultStore

    Note over C,R: run 1
    C->>P: run_pipeline(batches, process, store)
    P->>R: is_complete(0)
    R-->>P: false
    P->>F: process(batch 0)
    F-->>P: result 0
    P->>R: save(result 0)
    P->>R: is_complete(1)
    R-->>P: false
    P->>F: process(batch 1)
    F--xP: raises
    Note over P: no retry, nothing caught
    P--xC: same exception, no RunSummary
    Note over C,R: run 2, same store, same batches
    C->>P: run_pipeline(batches, process, store)
    P->>R: is_complete(0)
    R-->>P: true
    Note over P: skip batch 0
    P->>R: is_complete(1)
    R-->>P: false
    P->>F: process(batch 1)
    F-->>P: result 1
    Note over P: index matches
    P->>R: save(result 1)
    P-->>C: RunSummary(processed=1, skipped=1)
```

The rerun is started by the caller; nothing retries automatically. Run 2 skips batch 0 because the
store kept its result. Across real process restarts this needs the persistent store (#12, planned).
It also assumes batch 0 holds the same rows in both runs. With `ParquetBatchSource` the current DAO
does not guarantee that (known issue, ADR O2; PR #25 proposes the fix). With `AuthorBatchSource` it
holds for the same dataset and `authors_per_batch` (#21).

### 2c. AUTHOR batching across DAO chunks (implemented, #21)

Example with `authors_per_batch=1`. The DAO yields chunk 0 = posts of authors [0, 0, 1] and
chunk 1 = posts of authors [1, 1, 2]. Author 1 spans both chunks.

```mermaid
sequenceDiagram
    participant P as run_pipeline
    participant A as AuthorBatchSource
    participant D as ParquetDAO

    P->>A: next()
    A->>D: next chunk
    D-->>A: chunk 0 [0, 0, 1]
    Note over A: first group 0: start collecting, nothing to yield yet
    Note over A: group 1 appears: group 0 is complete
    A-->>P: Batch(index=0, 2 posts)
    P->>A: next()
    Note over A: keep the group 1 rows from chunk 0
    A->>D: next chunk
    D-->>A: chunk 1 [1, 1, 2]
    Note over A: group 1 continues: append rows
    Note over A: group 2 appears: group 1 is complete
    A-->>P: Batch(index=1, 3 posts from 2 chunks)
    P->>A: next()
    A->>D: next chunk
    D-->>A: end of stream
    Note over A: yield the final group
    A-->>P: Batch(index=2, 1 post)
    P->>A: next()
    A-->>P: StopIteration
```

A group is yielded only when a different group appears or the stream ends, so an author's posts are
never split. Validation is incremental: each chunk is checked when it arrives, so an error in a
later chunk is raised after earlier batches may already have been processed and saved (see 3b).

## 3. Activity diagrams

### 3a. `run_pipeline` (implemented)

```mermaid
flowchart TD
    A([start]) --> B{next batch?}
    B -- no --> Z([return RunSummary])
    B -- yes --> C{already complete?}
    C -- yes --> D[skipped += 1] --> B
    C -- no --> E[process batch]
    E --> F{index matches?}
    F -- no --> X([raise ValueError])
    F -- yes --> G[save result] --> H[processed += 1] --> B
    B -- source raises --> Y([exception propagates, no retry])
    E -- processor raises --> Y
    G -- store raises --> Y
```

Nothing is caught: an exception from the source, the processor or the store ends the run, reaches the
caller unchanged, and no `RunSummary` is returned. A mismatched result is never saved. Results saved
before the exception stay saved.

### 3b. `AuthorBatchSource` grouping (implemented, #21)

```mermaid
flowchart TD
    S([start: current = none, pending = empty]) --> A{next DAO chunk?}
    A -- DAO raises --> Y([exception propagates, pending group not yielded])
    A -- end of stream --> L{current is none?}
    L -- yes --> Z0([stop, nothing yielded])
    L -- no --> Z([yield the final group as a Batch, stop])
    A -- chunk --> V1{any null author_seq?}
    V1 -- yes --> X1([raise ValueError])
    V1 -- no --> V2{any negative author_seq?}
    V2 -- yes --> X2([raise ValueError])
    V2 -- no --> B["split the chunk into runs of author_seq // k"]
    B --> N{next run?}
    N -- no --> A
    N -- yes --> C{run group == current?}
    C -- yes --> D[append the run's rows to pending] --> N
    C -- no --> F{current is none?}
    F -- yes, first group --> G[current = run group, pending = empty] --> D
    F -- no --> E{run group lower than current?}
    E -- yes --> X3([raise ValueError: not ordered by author_seq])
    E -- no --> H[yield current group as a Batch] --> G
```

`k` is `authors_per_batch`; `k <= 0` is rejected earlier, in the constructor. The first group is
started without a yield, and the final group is yielded only at the end of the stream. A group whose
authors all have no posts yields no `Batch`, so indexes can have gaps. If the DAO raises, the group
still being collected is not yielded, so a processor never receives a partial author.

All checks run incrementally while the stream is read, not over the whole dataset upfront. A null,
negative or out-of-order `author_seq` in a later chunk raises only when that chunk arrives. Batches
yielded before then may already have been processed and saved by `run_pipeline`: a run is not atomic.

### 3c. Future failure handling (open, not implemented)

```mermaid
flowchart TD
    E[process batch fails] -.-> R[retry with backoff, not implemented]
    R -.-> I[isolate unit by unit, not implemented]
    I -.-> T{more than 5% failed?}
    T -. yes .-> S([stop run])
    T -. no .-> K([record failed units, continue])
    classDef open stroke-dasharray: 5 5
    class E,R,I,T,S,K open
```

This is the team guide's intended behavior ("שמירת תוצאות והתאוששות", saving results and recovery).
It is Open decision O3 and not assigned to an issue. Today a processor failure simply propagates,
as in 3a.
