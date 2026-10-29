# Canonical schema and Parquet ingestion/DAO

Companion to [`0001-canonical-dataset-schema.md`](0001-canonical-dataset-schema.md),
which records the decision. This document shows the flow: a concrete use case and
the sequence of calls behind it.

## Use case

**As a researcher**, I want to upload a dataset of authors and posts from any
platform, so that I can later run analyses (questionnaires, emotions, topics) over
it without worrying about the source format.

**Given** I have an authors CSV and a posts CSV, and I know which of my columns
hold the author id, post id, text and timestamp
**When** I call `ingestion.build_dataset()` with that mapping
**Then** I get back an `IngestionReport` showing how many rows were read and kept,
and why any were rejected, and `authors.parquet` / `posts.parquet` exist under my
output directory.

**Given** I don't want to hand-write a `ColumnMapping` in code every time
**When** I write the mapping as a small JSON file instead and call
`mapping_loader.load_mapping(path)`
**Then** I get back the same `ColumnMapping` object, validated the same way, ready
to pass straight into `build_dataset()`. This is a local-development convenience,
not where a dataset's mapping will live once the upload endpoint exists — that
belongs in Postgres, per `docs/team-guide.md`'s datasets registry.

**Given** a dataset has already been ingested
**When** an analysis module (e.g. a future questionnaire run) needs to process it
**Then** it asks `parquet_dao` for one batch at a time — never the whole dataset at
once — and batch *k* always returns the same rows, however many times it's asked.

**Given** a batch partially fails during analysis
**When** the pipeline retries just the failed unit of work
**Then** it can fetch exactly one author's posts via `get_author_posts()`, without
re-reading the batch it came from.

## Sequence: ingesting an upload

```mermaid
sequenceDiagram
    actor Caller as Caller (script / future upload endpoint)
    participant Loader as mapping_loader.load_mapping()
    participant Ingestion as ingestion.build_dataset()
    participant DuckDBClient as clients.duckdb.connection()
    participant DuckDB as DuckDB engine
    participant FS as Filesystem

    opt mapping comes from a config file, not hand-written code
        Caller->>Loader: load_mapping(path)
        Loader-->>Caller: ColumnMapping
    end

    Caller->>Ingestion: build_dataset(authors_csv, posts_csv, mapping, output_dir)
    Ingestion->>DuckDBClient: connection()
    DuckDBClient->>DuckDB: connect(memory_limit, temp_directory)
    DuckDBClient->>DuckDB: SET TimeZone='UTC'
    DuckDBClient-->>Ingestion: conn

    Ingestion->>DuckDB: DESCRIBE each CSV's real columns
    DuckDB-->>Ingestion: column names
    Note over Ingestion: validate the mapping against them;<br/>raise UnknownColumnError and stop if any is missing

    Ingestion->>DuckDB: build authors (dedupe by author_id,<br/>reject missing id, assign author_seq)
    DuckDB->>FS: write authors.parquet.building

    Ingestion->>DuckDB: build posts (join to authors scratch file,<br/>classify rejections, dedupe, assign post_seq)
    DuckDB->>FS: write posts.parquet.tmp

    Ingestion->>DuckDB: recompute num_posts from posts.parquet.tmp
    DuckDB->>FS: write authors.parquet.tmp

    Ingestion->>FS: os.replace(posts.parquet.tmp -> posts.parquet)
    Ingestion->>FS: os.replace(authors.parquet.tmp -> authors.parquet)
    Note over Ingestion,FS: each rename is atomic:<br/>a crash before this point leaves no partial output file

    Ingestion-->>Caller: IngestionReport
```

## Sequence: a pipeline reading batches

```mermaid
sequenceDiagram
    actor Pipeline as shared/pipeline.py (future consumer)
    participant DAO as datasets.parquet_dao
    participant DuckDB as DuckDB engine
    participant FS as authors.parquet / posts.parquet

    Pipeline->>DAO: num_batches(dataset_dir, BatchUnit.AUTHOR)
    DAO->>DuckDB: SELECT count(*) FROM read_parquet(authors.parquet)
    DuckDB->>FS: read
    DAO-->>Pipeline: total batch count

    loop for each batch index
        Pipeline->>DAO: read_author_batch(dataset_dir, index)
        DAO->>DuckDB: join authors/posts WHERE author_seq BETWEEN start AND end
        DuckDB->>FS: read
        DAO-->>Pipeline: pyarrow.Table (one author's rows together,<br/>same rows every time this index is asked)
        Pipeline->>Pipeline: process batch, write results
    end

    alt one unit in a batch fails
        Pipeline->>DAO: get_author_posts(dataset_dir, author_seq)
        DAO->>DuckDB: SELECT ... WHERE author_seq = ?
        DuckDB->>FS: read
        DAO-->>Pipeline: that author's posts only
        Pipeline->>Pipeline: retry just this unit
    end
```
