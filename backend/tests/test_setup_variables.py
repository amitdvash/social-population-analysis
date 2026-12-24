import subprocess
import sys
from pathlib import Path

from src.config import REPO_ROOT

SCRIPT = REPO_ROOT / "infra" / "check-setup-variables.py"


def check(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)], capture_output=True, text=True, check=False
    )


def make_repo(root: Path, env_example: str, compose: str, setup: str) -> Path:
    (root / ".env.example").write_text(env_example)
    (root / "docker-compose.yml").write_text(compose)
    (root / "setup.sh").write_text(setup)
    return root


def test_the_repository_handles_every_setting() -> None:
    result = check(REPO_ROOT)

    assert result.returncode == 0, result.stderr


def test_a_setting_setup_does_not_write_fails(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        env_example="JWT_SECRET=x\n# NEW_LIMIT=4g\n",
        compose="services:\n  api:\n    mem_limit: ${OTHER_LIMIT:?set it}\n",
        setup='write_env() {\n    say "JWT_SECRET=$(random_secret 48)"\n}\n',
    )

    result = check(repo)

    assert result.returncode == 1
    assert "NEW_LIMIT is an installation setting" in result.stderr
    assert "OTHER_LIMIT is an installation setting" in result.stderr
    assert "JWT_SECRET" not in result.stderr


def test_allowlisted_and_container_side_variables_pass(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        env_example="DATA_DIR=/data\n",
        compose='services:\n  db:\n    test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER}"]\n',
        setup="",
    )

    assert check(repo).returncode == 0


def test_a_setting_named_outside_write_env_is_not_written(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        env_example="# LLM_MODELS=[]\n",
        compose="services: {}\n",
        setup=(
            'write_env() {\n    say "SETUP_MODE=local"\n}\n\n'
            'help() {\n    say "LLM_MODELS=... in .env"\n}\n'
        ),
    )

    result = check(repo)

    assert result.returncode == 1
    assert "LLM_MODELS is an installation setting" in result.stderr
