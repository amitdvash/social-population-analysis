# Base images are pinned to an exact version so a rebuild never changes the base on its
# own. Raise the pins on purpose, to pick up security fixes (see infra/README.md).
FROM python:3.12.16-slim-trixie

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /usr/local/bin/uv

# The app runs as this user, not root. Its home holds the caches that uv and the
# analysis libraries write at run time (e.g. downloaded models). The fixed ids must
# match the owner of ./data on the server, which is bind-mounted at /app/data
# (infra/README.md).
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 --create-home app

# Install dependencies first for layer caching. The files stay owned by root: the app
# only reads them. Bytecode is compiled here because a read-only venv cannot cache it at
# run time, and every start would otherwise compile the libraries again.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --compile-bytecode

COPY alembic.ini ./
COPY alembic/ alembic/
COPY src/ src/

# Last, because it changes with every version and would rebuild what comes after it.
ARG APP_VERSION=""
ENV APP_VERSION=$APP_VERSION

USER app

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
