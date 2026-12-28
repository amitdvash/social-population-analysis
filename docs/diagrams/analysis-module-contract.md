# Diagrams: analysis module contract and integration

Companion to the [`adr`](../adr/analysis-module-contract.md) (ADR 0005). The engine's own
classes are in [`batch-pipeline-engine.md`](batch-pipeline-engine.md), and job statuses in
[`requirements/jobs.md`](../requirements/jobs.md). These diagrams show how one analysis
module plugs into them.

## Components

Solid: exists. Dashed: comes with each analysis module (questionnaire #16, emotions #123);
emotions is the first to exist. Bold: added by #13.

```mermaid
flowchart TB
    endpoint["Module endpoint<br/>POST .../runs"]:::future

    subgraph jobs["jobs/"]
        direction LR
        enqueue["runner.enqueue"] -- "RQ" --> runjob["run_job<br/>Heartbeat, report_progress"]
    end

    subgraph module["Analysis module"]
        direction LR
        handler["tasks.run(context)"]:::future
        processor["build_processor(params)"]:::future
    end

    subgraph shared["shared/ and datasets/"]
        direction LR
        resolve["resolve_dataset"]:::new
        analysis["parse_run_params<br/>run_analysis"]:::new
        engine["run_pipeline<br/>Post / AuthorBatchSource"]
        store["ParquetResultStore"]
    end

    subgraph storage["Storage"]
        direction LR
        pg[("PostgreSQL<br/>projects, datasets, jobs")]
        files[("DATA_DIR<br/>datasets/uuid/*.parquet<br/>results/job_id/")]
    end

    endpoint -. "get_dataset, then enqueue with a title" .-> enqueue
    runjob -- "JOB_TYPES handler" --> handler
    handler --> resolve
    handler --> analysis
    analysis -- "after metadata check" --> processor
    analysis --> engine
    engine -- "skip saved batches,<br/>save the rest" --> store
    engine -. "report_progress per batch" .-> runjob
    resolve --> pg
    runjob -- "status, progress, heartbeat" --> pg
    store -- "metadata.json, part-N.parquet" --> files
    engine -- "read posts" --> files

    classDef future stroke-dasharray: 5 5
    classDef new stroke-width:3px
```

## Sequence: one run, with resume

A first run and a resume take the same path: the same job, params and `results/job_<id>/`
give the same `metadata.json`, so saved batches are skipped.

```mermaid
sequenceDiagram
    participant Job as run_job (worker)
    participant Handler as module tasks.run
    participant Datasets as resolve_dataset
    participant Analysis as run_analysis
    participant Store as ParquetResultStore
    participant Pipeline as run_pipeline
    participant DB as PostgreSQL

    Job->>DB: queued to running, at this attempt
    Job->>Handler: handler(JobContext)
    Handler->>Handler: parse_run_params(context.params)
    Handler->>Datasets: resolve_dataset(project_id, dataset_id)
    Datasets->>DB: read datasets row
    Datasets-->>Handler: dataset_dir (or raises dataset_not_found)
    Handler->>Analysis: run_analysis(MODULE, params, dataset_dir, ...)
    Analysis->>Store: open run_dir with RunMetadata
    break stored metadata.json is valid but differs
        Store-->>Analysis: RunMetadataMismatchError
        Analysis-->>Job: raises RunConfigChangedError
        Job->>DB: running to failed (run_config_changed)
        Note over Job,Analysis: run ends: build_processor is never called
    end
    Analysis->>Analysis: build_processor(params)
    Analysis->>Pipeline: run_pipeline(batches, processor + schema check, store)
    loop every batch
        alt part file exists (resume)
            Pipeline->>Pipeline: skip
        else
            opt first batch not saved yet
                Pipeline->>Job: report_progress(done, total, starts_new_batches=True)
            end
            Pipeline->>Pipeline: process and check schema
            Pipeline->>Store: save part-N.parquet
        end
        Pipeline->>Job: report_progress(done, total)
        break job cancelled, or worker fenced (newer attempt, or no heartbeat for 5 min)
            Job-->>Pipeline: raises JobSupersededError
            Note over Job: run_job returns with no status change:<br/>the cancel, the newer attempt or the stale check owns the job
        end
        Job->>DB: progress_done, progress_total
    end
    alt a RunStoppingError, e.g. a used-up quota
        Pipeline-->>Job: raises it once the batches in flight are saved
        Job->>DB: running to stopped, with the reason
    else
        Job->>DB: running to succeeded
    end
```
