"""A worker fails at start, not at its first job, when it cannot load the app (#167)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from src.config import EXAMPLE_JWT_SECRET, REPO_ROOT

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="runs the containers' sh command")

# Every check that production adds passes with these.
PRODUCTION_SETTINGS = {
    "ENVIRONMENT": "production",
    "POSTGRES_HOST": "db.example",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "analysis",
    "POSTGRES_APP_USER": "app",
    "POSTGRES_APP_PASSWORD": "not-the-example-value",
    "REDIS_HOST": "queue.example",
    "REDIS_PORT": "6390",
    "JWT_SECRET": "x" * 32,
    "API_KEYS_SECRET": "k" * 32,
    "SESSION_COOKIE_SECURE": "true",
    "PUBLIC_BASE_URL": "https://analysis.example",
}


def start_worker(bin_dir: Path, service: str, **overrides: str) -> subprocess.CompletedProcess[str]:
    """Run the service's command from docker-compose.yml, with the real import and no real rq."""
    stubs = {
        # `uv run --no-sync <command>` runs the command, found on the PATH below.
        "uv": 'shift 2; exec "$@"',
        "rq": 'echo "rq $*"',
    }
    for name, script in stubs.items():
        (bin_dir / name).write_text(f"#!/bin/sh\n{script}\n")
        (bin_dir / name).chmod(0o755)
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    # Compose reads $$ as a literal $.
    command = [part.replace("$$", "$") for part in compose["services"][service]["command"]]
    path = os.pathsep.join([str(bin_dir), str(Path(sys.executable).parent), os.environ["PATH"]])
    return subprocess.run(
        command,
        cwd=REPO_ROOT / "backend",
        env={**PRODUCTION_SETTINGS, "PATH": path, **overrides},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("service", "queue"), [("worker-light", "light"), ("worker-heavy", "heavy")]
)
def test_a_worker_that_loads_the_app_starts_on_its_queue(
    tmp_path: Path, service: str, queue: str
) -> None:
    result = start_worker(tmp_path, service)

    assert result.returncode == 0, result.stderr
    assert result.stdout == f"rq worker --url redis://queue.example:6390/0 {queue}\n"


def test_a_worker_whose_settings_fail_validation_exits_before_taking_a_job(
    tmp_path: Path,
) -> None:
    result = start_worker(tmp_path, "worker-light", JWT_SECRET=EXAMPLE_JWT_SECRET)

    assert result.returncode != 0
    assert "JWT_SECRET is the public .env.example value" in result.stderr
    assert result.stdout == ""
