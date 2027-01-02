"""Fails when an installation setting is not handled by ./setup.sh (AGENTS.md, Setup impact).

A setting is a variable in .env.example, or one that a compose file reads from .env. It is
handled when write_env in setup.sh writes it (a line `say "NAME=`), or when ALLOWLIST below
names it with the reason an installation does not need it. Run from CI, through the backend
tests: python infra/check-setup-variables.py [repo root].
"""

import re
import sys
from pathlib import Path

ALLOWLIST = {
    "POSTGRES_HOST": "docker compose sets it for its services; only for running outside Docker",
    "REDIS_HOST": "docker compose sets it for its services; only for running outside Docker",
    "REDIS_PORT": "docker compose sets it; published only by the development override",
    "DATA_DIR": "the default, ./data, is what the compose files mount",
    "MODELS_DIR": "docker-compose.yml sets it for worker-heavy",
    "DUCKDB_MEMORY_LIMIT": "the default suits every installation",
    "MAX_ACTIVE_JOBS_PER_USER": "the default suits every installation",
    "LLM_PARALLEL_REQUESTS": "the default suits every installation",
    "APP_VERSION": "setup.sh and infra/deploy.sh take it from git on every start",
    "OPENROUTER_API_KEY": "a test key for the outbound check (infra/README.md); the app ignores it",
}

ENV_EXAMPLE_LINE = re.compile(r"^#? ?([A-Z][A-Z0-9_]*)=", re.MULTILINE)
# ${NAME, ${NAME:-...} or ${NAME:?...}, but not $${NAME}, which the container expands.
COMPOSE_VARIABLE = re.compile(r"(?<!\$)\$\{([A-Z][A-Z0-9_]*)")
SETUP_WRITES = re.compile(r'say "([A-Z][A-Z0-9_]*)=')
# write_env's body: from its first line to the first line that closes a function.
WRITE_ENV = re.compile(r"^write_env\(\) \{\n(.*?)^\}", re.MULTILINE | re.DOTALL)


def settings(root: Path) -> set[str]:
    names = set(ENV_EXAMPLE_LINE.findall((root / ".env.example").read_text()))
    for compose_file in root.glob("docker-compose*.yml"):
        names |= set(COMPOSE_VARIABLE.findall(compose_file.read_text()))
    return names


def unhandled(root: Path) -> list[str]:
    write_env = WRITE_ENV.search((root / "setup.sh").read_text())
    written = set(SETUP_WRITES.findall(write_env[1])) if write_env else set()
    return sorted(settings(root) - written - ALLOWLIST.keys())


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    missing = unhandled(root)
    for name in missing:
        print(
            f"{name} is an installation setting that setup.sh does not write. Make setup.sh "
            "write it, or add it with the reason to ALLOWLIST in infra/check-setup-variables.py.",
            file=sys.stderr,
        )
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
