# Social Population Analysis

Research platform for a Ben-Gurion University lab: upload social-media datasets and
run LLM questionnaires, emotion analysis and topic modeling on them.

Plan, architecture and team workflow: [`docs/team-guide.md`](docs/team-guide.md) (Hebrew).

## Setup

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

Run `uv run alembic upgrade head` again after every pull that adds files under
`backend/alembic/versions/`, or your local database falls behind the models.

To log in locally, create an admin for yourself (it prompts for the password):

```bash
uv run python -m src.accounts.cli create-admin --email <you@example.com> --full-name "<name>"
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
