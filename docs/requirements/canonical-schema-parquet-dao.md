# Requirements: canonical schema and Parquet ingestion/DAO

Companion to [`adr`](../adr/canonical-schema-parquet-dao.md) (the decision) and
[`diagrams`](../diagrams/canonical-schema-parquet-dao.md) (the sequence of calls).
User stories in Given/When/Then, per `docs/team-guide.md`'s requirements-doc
template.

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
