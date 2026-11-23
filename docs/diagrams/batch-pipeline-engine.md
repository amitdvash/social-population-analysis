# Diagrams: shared batch pipeline engine

Decisions in the [`adr`](../adr/batch-pipeline-engine.md); requirements in
[`requirements`](../requirements/batch-pipeline-engine.md).

## Engine components

```mermaid
classDiagram
    direction TB
    class ParquetDAO {
        +iter_post_batches(columns) Iterator
    }
    class PostBatchSource {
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
    PostBatchSource --> ParquetDAO : wraps chunks
    AuthorBatchSource --> ParquetDAO : regroups chunks
    PostBatchSource ..> Batch : yields
    AuthorBatchSource ..> Batch : yields
    run_pipeline ..> Batch : consumes Iterable
    run_pipeline ..> Processor : calls
    run_pipeline ..> ResultStore : uses
```
