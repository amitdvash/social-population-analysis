# Requirements: dataset upload and datasets registry

Module: `backend/src/datasets/`. Issues #46 and #115 (population column, FR-6). User stories in Given/When/Then, per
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

**Given** my authors file has a column that labels each author's population (e.g.
`role`: doctor / nurse)
**When** I choose it as the population column and upload
**Then** each author keeps its population, and the report shows how many kept authors
are in each population and how many have none (an empty value). Without a population
column, the dataset is still valid and all its authors form one population.

**Given** the column I chose as the population has more than four distinct values
**When** I upload
**Then** I get `422` saying how many values it has, and nothing is saved.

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
| POST | `/api/projects/{project_id}/datasets/{dataset_id}/selection-count` | project member | `SelectionIn`: `post_filters`, `populations` | `200` `SelectionCount`, added in #252 |
| GET | `/api/projects/{project_id}/datasets/{dataset_id}/post-scope` | project member | | `200` `PostScopeOut`: first and last post day, languages by posts (`null` without `lang`), added in #253 |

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
`posts_read`, `posts_kept`, `rejected_authors`, `rejected_posts`,
`population_counts`, `authors_without_population`). The list returns
the same shape. The mapping isn't returned, and storage paths never are.

### Population column (FR-6)

`mapping.authors.population` is optional: the name of one column of the authors file.

- **Stored:** `authors.parquet` always has a `population` column (string). The value is
  trimmed and kept case-sensitive (`Nurse` and `nurse` are two populations). An empty
  value, or no population column at all, is stored as null. An author with no population
  is kept, not rejected. Datasets uploaded before #115 have no `population` column in
  `authors.parquet` and `null` report fields; a reader treats the missing column as null.
- **Limit:** at most `MAX_POPULATIONS` = 4 distinct values among the **kept** authors, so
  a rejected row (a duplicate or a missing `author_id`) never counts. More is `422`
  `too_many_populations`, checked right after the authors are built, before the posts.
- **Report:** `population_counts` maps each value to its number of kept authors, and
  `authors_without_population` counts the kept authors with null. Both are `null` when no
  population column was chosen. JSONB doesn't keep key order, so a client sorts the values
  itself.
- **Upload wizard:** "Map columns" has an optional "Population (optional)" dropdown for the
  authors file. The chosen column is no longer offered as an extra column. The report step
  shows "Authors per population", with a "No population" row and each row's share of the
  kept authors.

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
        jsonb population_counts "value -> kept authors, null without a population column"
        int authors_without_population "null without a population column"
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

1. **Upload:** Starlette spools each file to a temporary file (in memory only up to
   1 MB), and the service copies it to `.staging/<uuid>/` in 1 MB chunks, counting
   bytes against the 10 GB limit. Neither step holds a whole file in memory.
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
nothing references it, and it is not cleaned up automatically yet (decision 4 below).

Two uploads with the same name at once: the service checks the name before ingesting,
so a taken name fails fast, and the `(project_id, name)` unique constraint decides a
race. The loser gets `409` and its files are deleted.

### In the browser (#158)

- The upload belongs to the app, not to the upload page: opening another page doesn't
  cancel it. The top bar shows "Uploading <name> · N%" while the files are sent, then
  "Converting <name>…" while the server runs steps 2 to 4.
- If the user stays on the page, the wizard shows the ingestion report as before. If
  they left, a toast says when it finished ("Dataset <name> uploaded. N posts kept.") or
  why it failed; a failure toast stays until closed.
- Closing or reloading the tab while the files are being sent asks first. Sending can't
  survive the page: leaving anyway cancels it, nothing is saved, and the user uploads it
  again. Resumable uploads are out of scope; most datasets upload in minutes.
- Once every byte is sent ("Converting"), the tab can close without asking: the server
  receives the whole request before the endpoint runs, then finishes steps 2 to 4 even if
  the browser has gone, and the dataset appears in the list.

## Non-functional requirements

- **Memory:** uploads are streamed to disk, and ingestion runs in DuckDB with
  `DUCKDB_MEMORY_LIMIT`, per the backend rule "never load a full dataset into memory".
- **File size:** the Figma upload screen says "CSV, up to 10 GB" per file. The API
  enforces 10 GB per file (`MAX_UPLOAD_FILE_BYTES`). nginx's
  `location ~ ^/api/projects/[0-9]+/datasets/?$` allows 10 GB per request (both files together),
  passes the body on as it arrives (`proxy_request_buffering off`), and waits up to
  300 s for the response.
- **Time:** `build_dataset()` converted 5,000 authors and 3M posts (300 MB of CSV) in
  2.8 s on a development laptop, so ingestion runs inside the request (decision 1). A real
  5.65 GB posts file (17.6M posts) took 157 s on a laptop, so a file near 10 GB may reach
  the 300 s limit.

## Error cases

| Case | Response |
|---|---|
| Not logged in | `401` |
| Not a member of the project, whether or not it exists | `403` (from `get_project_member`) |
| An admin, who is not a member, uses a project id that does not exist | `404` (from `get_project_member`) |
| `mapping` isn't valid JSON or doesn't match `ColumnMapping` | `422` `validation_error`, with the field (e.g. `mapping.authors.author_id`) |
| A mapped column isn't in its file | `422` `unknown_column`, the existing `UnknownColumnError` |
| A file isn't a readable CSV | `422` `unreadable_csv`. The message names neither file, because DuckDB's error holds the server path (ADR 0004, decision 9) |
| The population column has more than 4 distinct values among the kept authors | `422` `too_many_populations`, naming the column and the number of values |
| No posts kept after validation | `422` `no_posts_kept`, with the report in `details`, so the user sees why |
| Name already used in the project | `409` `dataset_name_taken` |
| One file larger than 10 GB | `413` `file_too_large`, naming the authors or posts file |
| The request larger than 10 GB | `413` from nginx, as nginx's HTML page, not an `ErrorResponse` |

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
- Dataset statistics and charts (`GET /datasets/{id}/stats`), added later in #161.
- Comparing analysis results per population, and limiting a run to one population (FR-7).
- Frontend screens: the upload wizard and the Datasets list come in sprint 3.

## Dependencies and decisions

Dependencies: #34 (Alembic, merged), #35 (`users`, `get_current_user`), #38 (`projects`,
`get_project_member`), and #59, which provides the shared pieces this module uses:
`BaseDAO` (the datasets DAO subclasses it), `Page[T]` (the list returns
`Page[DatasetOut]`) and `ErrorResponse` with the global error handler (the errors in the
table above use it). `POST /api/projects/{project_id}/datasets` and the ingestion flow
can be built before the others; the table and its foreign keys can't. The backend also
needs `python-multipart` for form uploads.

The four questions this doc left open were decided in #46. The full reasoning and
the rejected alternatives are in [`../adr/dataset-upload.md`](../adr/dataset-upload.md)
(ADR 0004).

1. **Inside the request, not a background job.** `build_dataset()` converted 5,000
   authors and 3M posts (300 MB of CSV) in 2.8 s on a development laptop, so `POST`
   ingests inside the request and returns `201`. nginx waits up to 300 s on this path.
   This is a documented exception to the backend rule that long work runs as a job
   (`backend/AGENTS.md`). Re-measure on a real lab dataset; if ingestion approaches a
   minute, it moves to a job (#39): `POST` returns `202` with a job id, and the row gets
   a `status` (`ingesting` / `ready` / `failed`). The Figma Datasets list already shows
   "Ingesting…", which only the job version uses.
2. **The row while ingesting:** does not apply while ingestion runs inside the request.
   A failed upload leaves no row and no files.
3. **The original CSVs are not kept.** Only the Parquet files stay; the row keeps the
   mapping as sent and the full report. Re-ingesting needs a new upload.
4. **Leftover staging folders after a process crash are not cleaned up automatically
   yet.** Nothing references them, and any folder in `.staging/` with no upload in
   progress can be deleted by hand. Automatic cleanup is left for later.
