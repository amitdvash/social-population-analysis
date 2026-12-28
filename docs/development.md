# Development guide

This guide takes you from `git clone` to the site running on your computer from your own
source, with the API reloading on every save. To install the platform for a lab instead,
use [`deployment.md`](deployment.md).

In development Docker runs the database, Redis, the API and the workers from your
checkout. The frontend runs outside Docker, on the Vite dev server. The backend
commands below (checks, migrations) run on your machine with uv, against the database
in Docker.

## 1. Prerequisites

- Git.
- Docker with Compose 2.24 or later ([install](https://docs.docker.com/get-started/get-docker/)).
  On Windows, work inside WSL with Docker Desktop.
- [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python
  3.12 for the project by itself.
- Node.js 26 or later, with npm. `frontend/.npmrc` sets `engine-strict`, so `npm ci`
  refuses an older Node.

## 2. Get the code and the settings

```bash
git clone https://github.com/amitdvash/social-population-analysis.git
cd social-population-analysis
cp .env.example .env
```

The values in `.env.example` are local-development defaults and work as they are.
`.env` is gitignored; never commit it.

On Linux, also create the data folders before the first start. The backend containers
run as uid 1000, and Docker would create these folders owned by root:

```bash
mkdir -p data models
```

If your uid is not 1000, run `sudo chown -R 1000:1000 data models` once. macOS and
Windows need neither step. Details are in "Local development" in
[`infra/README.md`](../infra/README.md#local-development).

## 3. Start the backend

```bash
docker compose up -d --build --wait
```

`docker compose up` reads `docker-compose.yml` and `docker-compose.override.yml`, the
development file. It starts:

| Service        | What it does in development                                                                                    | Port on your machine |
| -------------- | -------------------------------------------------------------------------------------------------------------- | -------------------- |
| `db`           | Postgres                                                                                                       | `127.0.0.1:5433`     |
| `redis`        | The job queues                                                                                                 | `127.0.0.1:6380`     |
| `api`          | Runs `alembic upgrade head`, then uvicorn with `--reload` on `backend/src`                                     | `127.0.0.1:8000`     |
| `worker-light` | 2 workers for the light queue (questionnaires). Each job loads the current source, so no restart is needed     | none                 |
| `worker-heavy` | 1 worker for the heavy queue (emotions and their model download)                                               | none                 |

The first start builds the backend image and can take a few minutes. `--wait` returns
when every service is healthy. To follow the logs:

```bash
docker compose logs -f api worker-light worker-heavy
```

The API answers at `http://127.0.0.1:8000/api/health`.

## 4. Install the backend tools

The checks, migrations and the frontend's type generation run on your machine:

```bash
cd backend
uv sync
uv run pre-commit install
cd ..
```

`pre-commit install` runs ruff, prettier and eslint on every commit. The frontend hooks
need `frontend/node_modules`, which the next step installs.

## 5. Start the frontend

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. Vite sends every `/api` request to the API on
`127.0.0.1:8000`, so the page and the API share one origin and need no CORS. The
frontend needs no `.env` of its own. In development, http://localhost:5173/kit shows every
design-system component.

## 6. Create your admin

A new database has no users. From another terminal, in the repository folder:

```bash
docker compose exec api uv run --no-sync python -m src.accounts.cli create-admin \
    --email <you@example.com> --full-name "<name>"
```

It asks for the password twice and does not echo it. Then log in on the site.

## 7. Turn on the features you work on

A new database starts with every optional feature off. Turn them on in Admin › Features,
or here:

```bash
docker compose exec api uv run --no-sync python -m src.features.cli enable emotions topics
docker compose exec api uv run --no-sync python -m src.features.cli list
```

- `emotions` starts a setup job on `worker-heavy` that downloads the models, about
  2.5 GB, into `models/`. The feature is ready when the download ends; `list` and the
  Features screen show the progress.
- `topics` only shows its pages for now.
- `password_reset_email` needs `SMTP_HOST`, which development leaves empty. Leave it off.
- `questionnaires` needs a language model. See below.

### A language model for questionnaires

The app offers the local models in `LLM_MODELS`, through Ollama, and the models of the
outside providers in `LLM_PROVIDERS`. For a local model, run the same `ollama` container the
server runs. Add these lines to `.env`:

```bash
OLLAMA_URL=http://ollama:11434
LLM_MODELS='[{"provider":"ollama","model":"llama3.1:8b","label":"Llama 3.1 8B (local)"}]'
COMPOSE_PROFILES=ollama
```

`COMPOSE_PROFILES` makes every `docker compose` command include the `ollama` service.
Then start it and turn the feature on:

```bash
docker compose up -d --wait
docker compose exec api uv run --no-sync python -m src.features.cli enable questionnaires
```

The first start downloads the Ollama image and the model, about 8.5 GB together, so
`--wait` can take a while. The model needs about 7 GB of memory while it runs. If you
already run Ollama on macOS or Windows (Docker Desktop), you can skip the container: set
`OLLAMA_URL=http://host.docker.internal:11434` instead, leave out `COMPOSE_PROFILES`,
and `ollama pull llama3.1:8b`.

To work with an outside provider, set `LLM_PROVIDERS=groq` (or `openrouter`, or both with a
comma), restart the containers, and save your own API key in Settings › LLM account. Runs on
it send posts out, so use synthetic data only.

## 8. Run the checks

These are the backend and frontend checks, the steps CI runs on every pull request
(`.github/workflows/backend.yml` and `frontend.yml`). This is their one list: the
AGENTS.md files point here. When one of those workflows changes, change this list in the
same pull request. Run them before you push. Infra changes have their own checks, in
[`infra/AGENTS.md`](../infra/AGENTS.md).

Backend, from `backend/`, with `db` running (the tests create and drop their own
database in it):

```bash
uv sync --locked
uv export --frozen --no-emit-project --no-hashes --output-file /tmp/requirements.txt
uvx pip-audit@2.10.1 --requirement /tmp/requirements.txt --no-deps --disable-pip
SKIP=eslint,prettier uv run pre-commit run --all-files
uv run mypy src
uv run pytest
```

The audit is required: CI fails on a known vulnerability in a locked package. `SKIP`
leaves eslint and prettier to the frontend checks, so the backend checks need no
`frontend/node_modules`.

Frontend, from `frontend/`:

```bash
npm ci
npm audit --audit-level=high
npm run api:generate && git diff --exit-code -- src/api/schema.d.ts
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
test -d dist && ! grep -rq 'Every component, in every state' dist
```

The last line checks that the `/kit` gallery, a development tool, is not in the
production build.

### When you change the API

`frontend/src/api/schema.d.ts` is generated from the backend. After you change an
endpoint, its input or its output, run `npm run api:generate` in `frontend/` and commit the
file. CI fails if it is out of date.

### When you change a model

Add a migration in the same pull request, from `backend/`:

```bash
uv run alembic revision --autogenerate -m "<what changed>"
```

Read the generated file before you commit it. The rules are in "Migrations" in
[`backend/AGENTS.md`](../backend/AGENTS.md#migrations).

## 9. After a pull

```bash
git pull
docker compose up -d --build --wait
cd backend && uv sync && uv run alembic upgrade head
cd ../frontend && npm ci
```

`--build` rebuilds the backend image when its dependencies changed. The API runs the
migrations only when its container starts, and a reload does not start it again, so run
`alembic upgrade head` yourself after every pull that adds files under
`backend/alembic/versions/`.

## Claude Code

`.claude/settings.json` enables two project plugins, but each developer installs them once:

```bash
npm install -g pyright
claude plugin install pyright-lsp@claude-plugins-official --scope project
claude plugin install security-guidance@claude-plugins-official --scope project
```

Then restart the session. Don't run `/init`: the instructions for AI tools live in
[`AGENTS.md`](../AGENTS.md), and `CLAUDE.md` only imports it.

## Troubleshooting

### Compose says to add `POSTGRES_APP_USER` to `.env`, or the API cannot log in to the database

The app connects as its own role, `POSTGRES_APP_USER`, not as the superuser
`POSTGRES_USER` (see "Database roles" in [`infra/README.md`](../infra/README.md#database-roles)).
Postgres creates that role only on a new volume. Compose refuses to start until both
variables are in `.env`. If your database was created before the role existed, do one of
these once:

- Keep your data: copy the `POSTGRES_APP_USER` and `POSTGRES_APP_PASSWORD` lines from
  `.env.example` into `.env`, then

  ```bash
  docker compose up -d --wait db
  docker compose exec db sh /docker-entrypoint-initdb.d/create-app-role.sh
  ```

- Start over: copy the same lines, then `docker compose down -v` (deletes your local
  database and Redis queue) and start again from step 3.

### Compose or the backend says that `API_KEYS_SECRET` is missing

Your `.env` is from before this setting existed. Copy its line from `.env.example` into
`.env`.

### Errors about a missing table or column

Your database is behind the code. From `backend/`, run `uv run alembic upgrade head`.

### A port is already in use

`db` and `redis` publish the ports in `POSTGRES_PORT` and `REDIS_PORT` in `.env`. Change
them there and run `docker compose up -d --wait` again. The API's port, 8000, is fixed in
`docker-compose.yml` and in the Vite proxy, so stop whatever else uses it. If 5173 is
busy, Vite takes the next free port and prints it; password reset links still point at
`PUBLIC_BASE_URL`.

### Uploads fail with a permission error

`data/` is not writable by uid 1000. See step 2.

### `npm ci` fails with an engine error

Your Node is older than 26. Install Node 26 or later.
