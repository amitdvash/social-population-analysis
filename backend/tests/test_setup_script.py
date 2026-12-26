"""./setup.sh and infra/deploy.sh on an installation from before API_KEYS_SECRET (#239)."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from src.config import REPO_ROOT

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="runs bash scripts")

# A local installation with one admin and no feature that needs its setup again.
FAKE_DOCKER = """#!/bin/sh
case "$*" in
    "compose version --short") echo 2.40.0 ;;
    "info --format {{.OperatingSystem}}") echo "Docker Desktop" ;;
    *count-admins) echo 1 ;;
esac
"""
# No upstream branch, so the scripts do not pull.
FAKE_GIT = "#!/bin/sh\nexit 1\n"
# The last line has no newline at its end, as an editor may leave it.
OLD_ENV = "SETUP_MODE=local\nJWT_SECRET=keep-me\nLLM_MODELS='[]'\nLOCAL_PORT=8080"


@pytest.fixture
def installation(tmp_path: Path) -> Path:
    """A copy of the scripts, with a ``.env`` to fill and fake docker and git commands."""
    root = tmp_path / "installation"
    (root / "infra").mkdir(parents=True)
    shutil.copy(REPO_ROOT / "setup.sh", root)
    shutil.copy(REPO_ROOT / "infra" / "deploy.sh", root / "infra")
    commands = tmp_path / "bin"
    commands.mkdir()
    for name, script in {"docker": FAKE_DOCKER, "git": FAKE_GIT}.items():
        (commands / name).write_text(script)
        (commands / name).chmod(0o755)
    return root


def write_env(root: Path, content: str) -> Path:
    env = root / ".env"
    env.write_text(content)
    env.chmod(0o600)
    return env


def run(root: Path, *command: str) -> subprocess.CompletedProcess[str]:
    path = os.pathsep.join([str(root.parent / "bin"), os.environ["PATH"]])
    return subprocess.run(
        command,
        cwd=root,
        env={**os.environ, "PATH": path},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("old_env", [OLD_ENV, f"{OLD_ENV}\nAPI_KEYS_SECRET=\n"])
def test_an_update_adds_a_missing_api_keys_secret_once(installation: Path, old_env: str) -> None:
    env = write_env(installation, old_env)

    first = run(installation, "bash", "setup.sh")
    updated = env.read_text()
    second = run(installation, "bash", "setup.sh")

    assert first.returncode == 0, first.stderr
    assert "Added a generated API_KEYS_SECRET to .env" in first.stdout
    assert updated.startswith(f"{old_env}\n")
    secret = re.search(r"^API_KEYS_SECRET=([0-9a-f]{96})$", updated, re.MULTILINE)
    assert secret
    assert secret[1] not in first.stdout + first.stderr
    assert env.stat().st_mode & 0o777 == 0o600
    assert second.returncode == 0, second.stderr
    assert "Added" not in second.stdout
    assert env.read_text() == updated


def test_an_update_keeps_an_existing_api_keys_secret(installation: Path) -> None:
    content = f"{OLD_ENV}\nAPI_KEYS_SECRET=chosen-by-the-owner\n"
    env = write_env(installation, content)

    result = run(installation, "bash", "setup.sh")

    assert result.returncode == 0, result.stderr
    assert env.read_text() == content


def test_a_deploy_without_the_secret_stops_with_the_command_that_adds_it(
    installation: Path,
) -> None:
    env = write_env(installation, "POSTGRES_APP_PASSWORD=x\nJWT_SECRET=y")

    refused = run(installation, "bash", "infra/deploy.sh")
    command = re.search(r"^ +(printf .*)$", refused.stderr, re.MULTILINE)
    assert command
    run(installation, "bash", "-c", command[1])
    after = run(installation, "bash", "infra/deploy.sh")

    assert refused.returncode == 1
    assert "API_KEYS_SECRET is missing from .env" in refused.stderr
    assert re.search(r"^JWT_SECRET=y\nAPI_KEYS_SECRET=[0-9a-f]{96}$", env.read_text(), re.MULTILINE)
    # It gets past this check, to the next setting this .env lacks.
    assert "SITE_DOMAIN is missing from .env" in after.stderr
