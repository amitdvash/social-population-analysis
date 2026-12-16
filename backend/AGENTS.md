# Backend rules

Python 3.12, managed with uv. Run everything through uv: `uv run pytest`,
`uv add <package>`. Never `pip install` into the project.

## Where code goes
Code is split by domain: one folder per feature under `src/`.
Every module has `router.py`, `schemas.py`, `models.py`, `dao.py`, `service.py`
once it exposes an API. Create other files only when they have content.

| File | Holds | Never |
|---|---|---|
| router.py | Endpoints: parse request, call service, return response (5-10 lines each) | logic, try/except, queries |
| schemas.py | Pydantic shapes the API receives and returns (the frontend contract) | internal-only objects |
| types.py | Pydantic objects passed between functions inside the backend | API shapes |
| models.py | SQLAlchemy tables | logic |
| dao.py | All database queries; subclass `shared.dao.BaseDAO` | business rules |
| service.py | Business logic; callable from tests and notebooks | imports from fastapi |
| tasks.py | Background entry point: open session, mark job, call service, mark done/failed | business logic |
| dependencies.py | FastAPI `Depends()` functions: current user, admin, project access | |
| constants.py / exceptions.py / utils.py | Fixed values / domain errors / domain-free helpers | |

Top-level folders:
- `clients/`: every outbound connection (Postgres, DuckDB, Redis, LLM providers).
  Open connections only here.
- `shared/`: code used by more than one module. `shared/pipeline.py` runs any
  batched processing over a dataset. `shared/text.py` holds text preprocessing helpers.
- `notebooks/`: experiments only. Import from `src`; never put logic here.

## Dependency direction
router / tasks -> service -> dao -> models
service -> clients (LLM), datasets.parquet_dao (dataset rows)
- Never the other way.
- A module may import from `shared`, `clients`, `accounts`, `projects`, `jobs` and
  `datasets`.
- Analysis modules (`questionnaires`, `emotions`, `topics`) never import each other.

## Rules
- Type hints on every function signature.
- PEP 8, enforced by ruff. Do not fight the formatter.
- Docstrings: PEP 257, Google style, on public functions and classes only.
  One summary line; add Args / Returns / Raises only when not obvious. Keep it short.
- Errors: services raise subclasses of `AppError` (`src/exceptions.py`) that set
  `status_code` and a stable `code` (a subclass without one fails at import). The
  handlers in `src/error_handlers.py` return every error, including invalid input,
  HTTP errors and unexpected crashes, as `ErrorResponse` (`code`, `message`, optional
  `details`). The message and details
  reach the client, so never put internal details in them. No try/except in routers. Never swallow exceptions;
  catch broad `Exception` only in `tasks.py` and `shared/pipeline.py`.
- Database: SQL only inside `dao.py`. Schema change = Alembic migration in the same PR.
  Exception: `datasets/ingestion.py` runs its own DuckDB SQL directly. It is a
  one-time file-to-Parquet conversion, not a query layer over stored data, so it
  does not belong in `parquet_dao.py`, which only reads what ingestion already wrote.
- Settings: read from `config.settings`; never `os.environ` directly.
- Data size: never load a full dataset into memory (no `pandas.read_csv` on uploads).
  Read through `datasets.parquet_dao` in batches. Inside batch processing, do not
  create one Pydantic object per row; a `Batch` holds lists or an Arrow table.
- Never modify uploaded source data. Preprocess per analysis, at run time, using the
  helpers in `shared/text.py`.
- Long work (anything over a few seconds) runs as a job: `tasks.py` + `run_pipeline`.
  Never inside a request.
  Exception: dataset upload (`POST /api/projects/{project_id}/datasets`) ingests inside
  the request. 3M posts took about 3 s to convert, so it stays well under nginx's 300 s
  on that path. Re-measure on a real dataset before relying on it for larger ones
  (`docs/adr/dataset-upload.md`).
  Exception: the emotions score reads (`/api/projects/{project_id}/emotions/runs/{job_id}/...`)
  aggregate the whole run inside the request (ADR 0006, decision 10). On a laptop, 1M posts
  took about 5–6 s per request; #173 measures it on the server and makes it faster.
- Analysis results are written only by `run_pipeline` (one Parquet part file per
  batch). Never write result files by hand.
- LLM calls only through `clients.llm.get_provider()`. Never call a vendor SDK
  directly. Prompts live in `prompts/` with a version; store that version with results.
- Never log or return user API keys.
- Every dataset, job and result belongs to a project. Check access only through
  `projects.dependencies`, never by hand.

## Migrations
Alembic, in `alembic/`. Apply these rules, and tell the developer when one applies to
what they are doing:
- A model change comes with a migration in the same PR:
  `uv run alembic revision --autogenerate -m "<what changed>"`. Read the generated file
  before committing; autogenerate misses some changes (a renamed column looks like a
  drop plus an add) and cannot see data migrations.
- After a pull that changes `alembic/versions/`, run `uv run alembic upgrade head`.
- Never edit a migration that is already merged to `main`; add a new one instead.
- If `test_migration_history_has_one_head` fails after merging `main`, another PR added
  a migration on the same parent. Set your unmerged migration's `down_revision` to
  main's head.
- Never call `Base.metadata.create_all()` in application code. Every schema change goes
  through a migration.
- Only the `api` service runs `alembic upgrade head`, when its container starts. Other
  services built from the same image (the worker, #39) never run migrations.
- Models live in `src/<module>/models.py`; `src.db_models.import_all_models()` finds
  them for both Alembic and the migration test. A model anywhere else is invisible to
  both.

## Tests
pytest, mirroring `src/`. Test services directly; override FastAPI dependencies
instead of mocking internals. Use the small sample dataset in `tests/data/`
(synthetic, never real lab data).

Tests that need Postgres take the `db_session` fixture (`tests/conftest.py`): one
throwaway database per run, migrated to head, and every test's writes rolled back,
commits included.

## API changes
After changing an API endpoint, its input or its output, run `npm run api:generate` from
`frontend/` and commit `src/api/schema.d.ts`. If the frontend no longer builds, fix the
frontend code that uses the changed fields in the same PR, then run the frontend checks.

## Checks before finishing
The local database must be running (`docker compose up -d --wait db`): the migration
test fails, not skips, without it. Run from `backend/`:
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
