# Requirements: dataset upload and datasets registry

Module: `backend/src/datasets/`. Issue #46. User stories in Given/When/Then, per
`docs/team-guide.md`'s requirements-doc template. Builds on
[`canonical-schema-parquet-dao.md`](canonical-schema-parquet-dao.md) (what
`build_dataset()` does) and [`auth.md`](auth.md) (`get_current_user`). Project
membership comes from #38 ([`projects.md`](projects.md)).

Decisions already taken and not reopened here:
- Every dataset belongs to a project. Membership is checked only through
  `get_project_member` from `projects/dependencies.py`.
- The project is in the URL path, `/api/projects/{project_id}/datasets`, because
  `get_project_member` reads `project_id` from the path for every project-scoped
  endpoint (decided in [`projects.md`](projects.md)).
- Someone who is not a member gets `403`, whether or not the project exists, so the
  response does not reveal which project ids exist. Only an admin, who may see every
  project, gets `404` for a project that does not exist (`projects.md`).
- Postgres holds the registry (name, path, counts, mapping). Posts and authors stay
  in Parquet.
- Uploaded source data is never modified.

## Summary

**As a researcher**, I want to upload my authors and posts files to a project and
see which datasets the project has, so that my team can run analyses on them
without passing files around.

## User stories

**Given** I am a member of a project, and I have an authors CSV, a posts CSV and a
column mapping
**When** I upload them with a dataset name
**Then** the files are converted to Parquet, the dataset appears in the project's
list, and I get back the dataset with its ingestion report: rows read and kept, and
how many were rejected for each reason.

**Given** my mapping names a column that isn't in the file, or isn't valid JSON in
the `ColumnMapping` shape
**When** I upload
**Then** I get `422` saying which column or field is wrong, and nothing is saved:
no registry row, no files.

**Given** I am not a member of the project
**When** I upload to it or list its datasets
**Then** I get `403`, and nothing is saved.

**Given** ingestion fails partway (a broken CSV, the disk fills up, the database
insert fails)
**When** the request ends
**Then** there is no registry row and no files left on disk for that upload, and I
can upload again.

**Given** I am a member of a project
**When** I list its datasets
**Then** I see every dataset in the project, whoever uploaded it, newest first.

## Input and output

### Endpoints

| Method | Path | Who | Request | Success |
|---|---|---|---|---|
| POST | `/api/projects/{project_id}/datasets` | project member | `multipart/form-data`, below | `201` `DatasetOut` |
| GET | `/api/projects/{project_id}/datasets` | project member | query: `page`, `page_size` | `200` `Page[DatasetOut]` |

The project comes from the path, not from a form field or a query parameter:
`get_project_member` reads `project_id` from the path and returns the project access
(see [`projects.md`](projects.md)).

`POST /api/projects/{project_id}/datasets` form fields:

| Field | Type | Rule |
|---|---|---|
| `name` | string | Trimmed, 1–100 chars, unique within the project |
| `authors_file` | file | CSV with a header row |
| `posts_file` | file | CSV with a header row |
| `mapping` | string | JSON matching `ColumnMapping` (`datasets/types.py`), the same shape as `backend/tests/data/datasets/mapping.json` |

The mapping travels as one JSON form field because a multipart request can't
carry a nested JSON body next to files. It is parsed with
`ColumnMapping.model_validate_json`, so a bad shape is a normal `422`.

`DatasetOut`: `id`, `project_id`, `name`, `uploaded_by` (user id and full name),
`created_at`, `report` (`IngestionReport`: `authors_read`, `authors_kept`,
`posts_read`, `posts_kept`, `rejected_authors`, `rejected_posts`). The list returns
the same shape. The mapping isn't returned, and storage paths never are.

### Data model

```mermaid
erDiagram
    projects ||--o{ datasets : has
    users ||--o{ datasets : uploaded
    datasets {
        int id PK
        int project_id FK
        int uploaded_by FK "users.id"
        string name "unique per project"
        string storage_dir "relative to DATA_DIR, e.g. datasets/<uuid>"
        int authors_read
        int authors_kept
        int posts_read
        int posts_kept
        jsonb rejected_authors "reason -> count"
        jsonb rejected_posts "reason -> count"
        jsonb column_mapping "ColumnMapping as sent"
        datetime created_at
    }
```

Rejected rows are `read - kept`; the JSONB columns hold the breakdown by
`RejectionReason`, as in `IngestionReport`.

### Files on disk

```
DATA_DIR/datasets/
├── <uuid>/                 one folder per dataset
│   ├── authors.parquet
│   └── posts.parquet
└── .staging/<uuid>/        in-progress uploads only
```

The folder is a random UUID, not the database id, so it can be named before the row
exists. `storage_dir` is stored relative to `DATA_DIR`, so moving the data directory
only means changing one setting.

## Flow and failure handling

```
1. Upload     authors.csv + posts.csv  ->  .staging/<uuid>/
2. Parquet    build_dataset(): validate, drop invalid rows, write
              authors.parquet + posts.parquet in the same folder
3. Move       delete the two CSVs, move the folder to datasets/<uuid>/
4. Register   insert the row into the datasets table and commit
```

1. **Upload:** FastAPI streams both files to `.staging/<uuid>/`, never into memory.
2. **Parquet:** check that the mapped columns exist, then run `build_dataset()`
   with its output in the same staging folder. This is the only step that reads the
   CSVs, and it produces the ingestion report.
3. **Move:** delete the CSVs, then move the folder to `datasets/<uuid>/` in one
   step (`os.replace`, same filesystem). From here on, analyses read only the
   Parquet files, through `ParquetDAO`.
4. **Register:** insert the registry row and commit.

If any step fails, the service deletes `.staging/<uuid>/`, and if step 4 fails it
also deletes `datasets/<uuid>/`. This matters because `build_dataset()` doesn't
clean up after itself: a failure leaves `*.tmp` and `*.building` files in its
output folder. A process crash in the middle can still leave a staging folder;
nothing references it, and it is removed later (open question 4).

## Non-functional requirements

- **Memory:** uploads are streamed to disk, and ingestion runs in DuckDB with
  `DUCKDB_MEMORY_LIMIT`, per the backend rule "never load a full dataset into memory".
- **File size:** the Figma upload screen says "CSV, up to 5 GB" per file. nginx
  currently has no `client_max_body_size`, so it rejects anything over its 1 MB
  default; it needs raising for `POST /api/projects/{project_id}/datasets` (#46, with
  Amit for `infra/`). The path has a variable segment, so the nginx `location` needs a
  regex such as `~ ^/api/projects/[0-9]+/datasets$`.
- **Time:** unknown for a real dataset (millions of posts); see open question 1.

## Error cases

| Case | Response |
|---|---|
| Not logged in | `401` |
| Not a member of the project, whether or not it exists | `403` (from `get_project_member`) |
| An admin, who is not a member, uses a project id that does not exist | `404` (from `get_project_member`) |
| `mapping` isn't valid JSON or doesn't match `ColumnMapping` | `422` with the field |
| A mapped column isn't in its file | `422`, the existing `UnknownColumnError` |
| A file isn't a readable CSV | `422` "Couldn't read `<file>` as CSV" |
| No posts kept after validation | `422`, with the report, so the user sees why |
| Name already used in the project | `409` |
| File larger than the limit | `413` |

In every error case, nothing is saved.

## Permissions

| Action | Not a member | Member | Owner | Admin |
|---|---|---|---|---|
| Upload a dataset to the project | no | yes | yes | yes |
| List the project's datasets | no | yes | yes | yes |

Per the team guide, an owner can also delete datasets; deleting is out of scope here.

## Reproducibility

The registry row keeps the column mapping exactly as sent and the full ingestion
report, so anyone can see how a dataset was built. Re-ingesting needs the original
CSVs, which are not kept in this version (open question 3).

## Out of scope

- Deleting a dataset and its files (owner only, separate issue).
- A SQL database as a source; only CSV for now.
- Dataset statistics and charts (`GET /datasets/{id}/stats`).
- Frontend screens: the upload wizard and the Datasets list come in sprint 3.

## Dependencies and open questions

Dependencies: #34 (Alembic, merged), #35 (`users`, `get_current_user`), #38 (`projects`,
`get_project_member`), and #59, which provides the shared pieces this module uses:
`BaseDAO` (the datasets DAO subclasses it), `Page[T]` (the list returns
`Page[DatasetOut]`) and `ErrorResponse` with the global error handler (the errors in the
table above use it). `POST /api/projects/{project_id}/datasets` and the ingestion flow
can be built before the others; the table and its foreign keys can't. The backend also
needs `python-multipart` for form uploads.

1. **Inside the request, or a background job (#39)?** nginx closes a request after
   60 s by default (`proxy_read_timeout`). Proposal: measure `build_dataset()` on a
   realistic file (a few thousand authors, ~3M posts). If it fits comfortably, run it
   in the request for now. If not, ingestion becomes a job once #39 lands:
   `POST` returns `202` with a job id, and the registry row gets a `status`
   (`ingesting` / `ready` / `failed`). The Figma Datasets list already shows
   "Ingesting…", which assumes the job version.
2. **If it becomes a job,** "nothing saved on failure" no longer holds: the row
   exists while ingesting. Proposal: keep the row as `failed` with the error so the
   user sees what happened, and still delete its files.
3. **Keep the original CSVs?** Keeping them allows re-ingesting if the validation
   rules change, at about twice the disk space. Proposal: don't keep them in this
   version.
4. **Leftover staging folders after a crash:** delete folders older than 24 hours at
   API start-up, or in a periodic cleanup with #39's stale-job check?
