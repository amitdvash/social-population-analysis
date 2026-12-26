# Diagrams: canonical schema and Parquet ingestion/DAO

Companion to [`adr`](../adr/canonical-schema-parquet-dao.md) (the decision) and
[`requirements`](../requirements/canonical-schema-parquet-dao.md) (the use case).
Sequence diagrams for the two flows the requirements doc describes.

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
    participant DAO as ParquetDAO instance
    participant DuckDB as DuckDB engine
    participant FS as authors.parquet / posts.parquet

    Pipeline->>DAO: ParquetDAO(dataset_dir, batch_size)
    Note over DAO: dataset_dir and batch_size are fixed for this<br/>reader's lifetime; every call below only takes<br/>the one input that actually varies

    Pipeline->>DAO: iter_post_batches()
    DAO->>DuckDB: one connection, one SELECT ... ORDER BY post_seq
    loop fetchmany(batch_size) until exhausted
        DuckDB->>FS: read
        DAO-->>Pipeline: (batch_index, pyarrow.Table of posts)
        Pipeline->>Pipeline: accumulate by author_seq; when it changes,<br/>the previous author is complete, send it to processing
    end

    opt a run on some authors or some posts
        Pipeline->>DAO: iter_post_batches(selection)
        Note over DAO: selection is a PostSelection: author_seqs<br/>and post_filters, applied in the same SELECT
        DAO-->>Pipeline: same (batch_index, posts) stream, only the selected posts
    end

    alt one unit in a batch fails
        Pipeline->>DAO: get_author_posts(author_seq)
        DAO->>DuckDB: SELECT ... WHERE author_seq = ?
        DuckDB->>FS: read
        DAO-->>Pipeline: that author's posts only
        Pipeline->>Pipeline: retry just this unit
    end
```
