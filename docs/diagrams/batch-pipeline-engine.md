# Diagrams: shared batch pipeline engine

Companion to [`adr`](../adr/batch-pipeline-engine.md) (the decisions) and
[`requirements`](../requirements/batch-pipeline-engine.md) (what is implemented, planned or open).

**Legend.**

| Mark | Meaning |
|---|---|
| no status mark, or `implemented` | **Implemented** on `feature/10-parquet-batch-source` (#9–#11 and #21). `ParquetDAO` comes from Omri's PR #5. |
| `<<planned>>` | **Planned** in #12 or #13. It does not exist yet. |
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
        +iter_batches() Iterator~Batch~
    }
    class run_pipeline {
        <<function>>
        +run_pipeline(batches, process, store) RunSummary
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
    ParquetBatchSource --> ParquetDAO : wraps
    AuthorBatchSource --> ParquetDAO : regroups
    run_pipeline ..> ParquetBatchSource : batches
    run_pipeline ..> AuthorBatchSource : batches
    run_pipeline ..> Processor : calls
    run_pipeline ..> ResultStore : uses
```

`ParquetDAO.iter_post_batches()` yields `(batch_index, pa.Table)` pairs. Only `iter_post_batches()`
is shown, because it is the only DAO method the engine calls. Both sources read that one stream and
yield the same type:

```mermaid
flowchart LR
    P[ParquetBatchSource<br/>POST batches] --> B[["Batch(index, table)"]]
    A[AuthorBatchSource<br/>AUTHOR batches] --> B
    B --> R["run_pipeline (unchanged)"]
```

| Source | Strategy | `Batch.index` | Same batches on every run? |
|---|---|---|---|
| `ParquetBatchSource(dao)` | POST: the DAO's chunks of at most `batch_size` posts | the DAO's chunk index | Not guaranteed (ADR O2, requirements R1) |
| `AuthorBatchSource(dao, authors_per_batch)` | AUTHOR: whole authors, never split across batches | `author_seq // authors_per_batch` | Yes, for the same dataset and `authors_per_batch`, whatever the DAO's chunking |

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
| `ParquetResultStore`, the persistent store | Planned (draft) | #12 |
| `RunCommand` | Planned (draft); will choose the source (POST or AUTHOR) | #13 |
| `QuestionnaireProcessor` | Open. The source side is available (`AuthorBatchSource`, #21); the adapter is still open | ADR O1 |
| `estimate_author` | Implemented on Tamara's branch #16; not integrated | Tamara |

`estimate_author` works per author and returns a Pydantic `AuthorEstimate`, not a `BatchResult`, so
it does not fit `Processor` as it is. `AuthorBatchSource` (#21) already delivers batches of whole
authors. How to turn `estimate_author` into a `Processor` over those batches is still Open decision O1
in the ADR.

## 2. Sequence diagrams

### 2a. One run (implemented flow)

```mermaid
sequenceDiagram
    participant C as Caller
    participant S as Source
    participant P as run_pipeline
    participant F as Processor
    participant R as ResultStore

    C->>P: run_pipeline(batches, process, store)
    loop each batch, one at a time
        P->>S: next batch
        S-->>P: Batch
        P->>R: is_complete(index)
        alt complete
            Note over P: skipped += 1
        else not complete
            P->>F: process(batch)
            F-->>P: BatchResult
            Note over P: index must match
            P->>R: save(result)
            Note over P: processed += 1
        end
    end
    P-->>C: RunSummary
```

*Caller* is a test today; a CLI is planned in #13. *Source* is `ParquetBatchSource` or
`AuthorBatchSource`, and both read from `ParquetDAO` lazily. *Processor* and *ResultStore* are only test fakes today. A persistent
store is planned in #12.

### 2b. Failure, then rerun (implemented against an in-memory store)

```mermaid
sequenceDiagram
    participant C as Caller
    participant P as run_pipeline
    participant F as Processor
    participant R as ResultStore

    C->>P: run 1
    P->>F: process(batch 0)
    F-->>P: result 0
    P->>R: save(result 0)
    P->>F: process(batch 1)
    F--xP: raises
    Note over P: no retry, nothing caught
    P--xC: same exception, no RunSummary
    C->>P: run 2
    P->>R: is_complete(0)
    R-->>P: true, skip
    P->>F: process(batch 1)
    P-->>C: RunSummary
```

Run 2 skips batch 0 because the store kept its result. Across real process restarts this needs the
persistent store (#12, planned). It also assumes batch 0 holds the same rows in both runs. With
`ParquetBatchSource` that is not guaranteed (ADR O2). With `AuthorBatchSource` it holds for the same
dataset and `authors_per_batch` (#21).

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
caller unchanged, and no `RunSummary` is returned. A mismatched result is never saved.

### 3b. `AuthorBatchSource` grouping (implemented, #21)

```mermaid
flowchart TD
    A([next DAO chunk]) --> B[split into runs of author_seq // k]
    B --> N{next run?}
    N -- no --> A
    N -- yes --> C{same group as the current one?}
    C -- yes --> D[append the run's rows] --> N
    C -- no --> E{lower than the current group?}
    E -- yes --> X([raise ValueError])
    E -- no --> F[yield the current group as a Batch, start a new group] --> D
    A -- end of stream --> Z([yield the last group])
```

A group whose authors all have no posts yields no `Batch`, so indexes can have gaps. If the DAO
raises, the group still being collected is not yielded, so a processor never receives a partial author.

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
