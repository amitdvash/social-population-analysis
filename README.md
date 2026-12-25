# Social Population Analysis

Research platform for a Ben-Gurion University lab: upload social-media datasets and
run LLM questionnaires, emotion analysis and topic modeling on them.

Plan, architecture and team workflow: [`docs/team-guide.md`](docs/team-guide.md) (Hebrew).

## Install

To run the platform for a lab, on a server or on one computer, clone the repository and
run the installer from its folder:

```bash
git clone https://github.com/amitdvash/social-population-analysis.git
cd social-population-analysis
./setup.sh
```

It asks for a mode. Local runs the site at `http://localhost:8080` on this computer.
Server runs it on your domain over HTTPS, and needs Ubuntu LTS with sudo, a DNS record
pointing the domain at the server, and ports 80 and 443 open. Both need Docker with
Compose 2.24 or later ([install](https://docs.docker.com/get-started/get-docker/)); on Windows, run it
inside WSL with Docker Desktop. To update later, run `./setup.sh` again: it keeps your
settings and data and asks nothing. The full guide, with what to prepare, backup and
troubleshooting, is [`docs/deployment.md`](docs/deployment.md).

## Development setup

Requires Git, Docker, [uv](https://docs.astral.sh/uv/getting-started/installation/)
and Node.js.

```bash
cp .env.example .env   # local-development defaults; change if needed
docker compose up -d --wait db
cd backend
uv sync
uv run alembic upgrade head
uv run pre-commit install
```

The app connects as its own role, `POSTGRES_APP_USER`, not as the superuser
`POSTGRES_USER` (see "Database roles" in `infra/README.md`). Postgres creates that role
only on a new volume. Compose refuses to start until both variables are in `.env`. If
your database was created before the role existed, do one of these once:

- Keep your data: copy the `POSTGRES_APP_USER` and `POSTGRES_APP_PASSWORD` lines from
  `.env.example` into `.env`, then

  ```bash
  docker compose up -d --wait db
  docker compose exec db sh /docker-entrypoint-initdb.d/create-app-role.sh
  ```

- Start over: copy the same lines, then `docker compose down -v` (deletes your local
  database and Redis queue) and the setup above.

Run `uv run alembic upgrade head` again after every pull that adds files under
`backend/alembic/versions/`, or your local database falls behind the models.

To log in locally, create an admin for yourself (it prompts for the password):

```bash
uv run python -m src.accounts.cli create-admin --email <you@example.com> --full-name "<name>"
```

A new database starts with every optional feature off. Turn on the ones you work on, here
or in Admin › Features (emotions then downloads its models through `worker-heavy`):

```bash
uv run python -m src.features.cli enable topics emotions
```

### Claude Code

The project plugins are enabled in `.claude/settings.json`, but each developer
installs them once:

```bash
npm install -g pyright
claude plugin install pyright-lsp@claude-plugins-official --scope project
claude plugin install security-guidance@claude-plugins-official --scope project
```

Don't run `/init`. The instructions for AI tools live in `AGENTS.md`.

## Checks

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
```

## Data

Never commit data. Sample datasets are shared outside the repository.
