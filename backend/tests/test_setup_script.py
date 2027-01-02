"""./setup.sh and infra/deploy.sh on an installation from before API_KEYS_SECRET (#239),
the questions of a first run, and ./setup.sh resize.
"""

import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from src.clients.llm.registry import PROVIDERS
from src.config import REPO_ROOT

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="runs bash scripts")

# A local installation with one admin and no feature that needs its setup again.
FAKE_DOCKER = """#!/bin/sh
case "$*" in
    "compose version --short") echo 2.40.0 ;;
    "info --format {{.NCPU}} {{.MemTotal}}") echo "8 16000000000" ;;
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
    shutil.copy(REPO_ROOT / "infra" / "sizing.sh", root / "infra")
    shutil.copy(REPO_ROOT / "infra" / "app-version.sh", root / "infra")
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


def run(root: Path, *command: str, answers: str = "") -> subprocess.CompletedProcess[str]:
    path = os.pathsep.join([str(root.parent / "bin"), os.environ["PATH"]])
    return subprocess.run(
        command,
        cwd=root,
        env={**os.environ, "PATH": path},
        input=answers,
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


@pytest.mark.parametrize(
    ("replies", "providers"),
    [
        ([""], ""),
        (["groq"], "groq"),
        (["openrouter groq"], "openrouter,groq"),
        # A wrong name is asked again, also next to a right one.
        (["groq, grok", "groq,openrouter"], "groq,openrouter"),
    ],
)
def test_a_new_installation_allows_only_the_outside_providers_its_owner_named(
    installation: Path, replies: list[str], providers: str
) -> None:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = str(free.getsockname()[1])
    # The mode, the port, no local model, the providers, the recommended share of the machine
    # and its summary, no email, no optional feature, the admin's email and name.
    answers = ["local", port, "n", *replies, "", "", "", "", "admin@example.org", "Admin"]

    result = run(installation, "bash", "setup.sh", answers="\n".join([*answers, ""]))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "leave this machine" in result.stdout
    assert "may store them or train on them" in result.stdout
    env = (installation / ".env").read_text()
    assert f"LLM_PROVIDERS={providers}\n" in env
    assert "RESOURCE_SHARE=small\nCONCURRENT_PEOPLE=5\nSIZED_FOR='8 cores, 14 GiB'\n" in env


def test_setup_offers_every_outside_provider() -> None:
    offered = re.search(
        r"^OUTSIDE_LLM_PROVIDERS='(.*)'$", (REPO_ROOT / "setup.sh").read_text(), re.MULTILINE
    )

    assert offered
    outside = {name for name, provider in PROVIDERS.items() if provider.sends_posts_out}
    assert set(offered[1].split()) == outside


SIZED_ENV = """SETUP_MODE=local
API_KEYS_SECRET=keep-me
LIGHT_WORKERS=2
HEAVY_WORKERS=1
HEAVY_WORKER_MEM_LIMIT=6g
OMP_NUM_THREADS=6
LLM_MODELS='[]'
OLLAMA_NUM_THREADS=0
CPU_SET=
POSTGRES_MAX_CONNECTIONS=100
RESOURCE_SHARE=most
CONCURRENT_PEOPLE=5
SIZED_FOR='8 cores, 14 GiB'
LOCAL_PORT=8080
"""


def set_machine(root: Path, cores: int, gib: int) -> None:
    docker = root.parent / "bin" / "docker"
    docker.write_text(FAKE_DOCKER.replace("8 16000000000", f"{cores} {gib * 1024**3}"))


def test_resize_changes_only_the_sizes_and_only_after_a_yes(installation: Path) -> None:
    env = write_env(installation, SIZED_ENV)
    set_machine(installation, 64, 256)

    # The share it has now, its summary, no.
    refused = run(installation, "bash", "setup.sh", "resize", answers="\n\nn\n")
    unchanged = env.read_text()
    # About half, its summary, yes, no restart.
    accepted = run(installation, "bash", "setup.sh", "resize", answers="2\n\ny\nn\n")

    assert refused.returncode == 0, refused.stderr
    assert "Most of it   (now)" in refused.stdout
    assert unchanged == SIZED_ENV
    assert accepted.returncode == 0, accepted.stderr
    assert re.search(r"Questionnaires at the same time +2 -> 10\n", accepted.stdout)
    assert re.search(r"Processor cores the system may use +all -> 32\n", accepted.stdout)
    assert env.read_text() == SIZED_ENV.replace("LIGHT_WORKERS=2", "LIGHT_WORKERS=10").replace(
        "HEAVY_WORKERS=1", "HEAVY_WORKERS=4"
    ).replace("OMP_NUM_THREADS=6", "OMP_NUM_THREADS=7").replace(
        "OLLAMA_NUM_THREADS=0", "OLLAMA_NUM_THREADS=30"
    ).replace("CPU_SET=", "CPU_SET=0-31").replace("SHARE=most", "SHARE=balanced").replace(
        "8 cores, 14 GiB", "64 cores, 256 GiB"
    )
    assert env.stat().st_mode & 0o777 == 0o600
    backup = installation / ".env.before-resize"
    assert backup.read_text() == SIZED_ENV
    assert backup.stat().st_mode & 0o777 == 0o600


def test_resize_works_on_a_server_whose_env_was_written_by_hand(installation: Path) -> None:
    old = "SITE_DOMAIN=analysis.example.org\nLIGHT_WORKERS=8\nHEAVY_WORKERS=1"
    env = write_env(
        installation, f'{old}\nOLLAMA_MEM_LIMIT=8.5g\nLLM_MODELS=\'[{{"provider":"ollama"}}]\''
    )
    set_machine(installation, 64, 256)

    # Most of it, more people, about 20, the summary, yes, no restart.
    result = run(installation, "bash", "setup.sh", "resize", answers="\np\n2\n\ny\nn\n")

    assert result.returncode == 0, result.stderr
    # 4 GiB for the base, 9 for the local model, 8 heavy workers of 6 and 40 light ones of 0.5.
    assert "about 175 GB of memory stay free" in result.stdout
    assert "To restart later: ./infra/deploy.sh" in result.stdout
    updated = env.read_text()
    assert updated.startswith("SITE_DOMAIN=analysis.example.org\nLIGHT_WORKERS=40\n")
    assert "\nCONCURRENT_PEOPLE=20\n" in updated


def test_an_update_keeps_the_sizes_and_says_when_the_machine_changed(installation: Path) -> None:
    env = write_env(installation, SIZED_ENV)

    same = run(installation, "bash", "setup.sh")
    set_machine(installation, 64, 256)
    grown = run(installation, "bash", "setup.sh")

    assert same.returncode == 0, same.stderr
    assert "This computer changed" not in same.stdout
    assert grown.returncode == 0, grown.stderr
    assert "This computer changed" in grown.stdout
    assert env.read_text() == SIZED_ENV


def test_an_unknown_command_changes_nothing(installation: Path) -> None:
    result = run(installation, "bash", "setup.sh", "rezise")

    assert result.returncode == 1
    assert 'unknown command "rezise"' in result.stderr


def test_resize_needs_an_installation(installation: Path) -> None:
    result = run(installation, "bash", "setup.sh", "resize")

    assert result.returncode == 1
    assert "no installation to resize" in result.stderr


def test_resize_never_offers_enter_for_more_than_a_small_share_took(installation: Path) -> None:
    env = write_env(installation, SIZED_ENV.replace("SHARE=most", "SHARE=small"))
    set_machine(installation, 12, 24)

    result = run(installation, "bash", "setup.sh", "resize", answers="\n\ny\nn\n")

    assert result.returncode == 0, result.stderr
    assert "As little as possible   (now)" in result.stdout
    assert "RESOURCE_SHARE=small\n" in env.read_text()


def test_resize_plans_for_fewer_people_when_the_machine_cannot_hold_them(
    installation: Path,
) -> None:
    env = write_env(installation, SIZED_ENV.replace("PEOPLE=5", "PEOPLE=50"))
    set_machine(installation, 16, 32)

    result = run(installation, "bash", "setup.sh", "resize", answers="\n\ny\nn\n")

    assert result.returncode == 0, result.stderr
    assert "\nLIGHT_WORKERS=10\n" in env.read_text()


def test_a_reply_with_a_space_goes_back_and_accepts_nothing(installation: Path) -> None:
    env = write_env(installation, SIZED_ENV)
    set_machine(installation, 64, 256)

    # Most of it, back, as little as possible, the summary, yes, no restart.
    result = run(installation, "bash", "setup.sh", "resize", answers="1\nb \n3\n\ny\nn\n")

    assert result.returncode == 0, result.stderr
    assert "RESOURCE_SHARE=small\n" in env.read_text()


def test_another_amount_is_kept_by_enter_on_the_next_resize(installation: Path) -> None:
    env = write_env(installation, SIZED_ENV)
    set_machine(installation, 64, 256)

    # Another amount, back, another amount, a quarter, its summary, yes, no restart.
    chosen = run(installation, "bash", "setup.sh", "resize", answers="4\n3\n4\n2\n\ny\nn\n")
    saved = env.read_text()
    again = run(installation, "bash", "setup.sh", "resize", answers="\n\n")

    assert chosen.returncode == 0, chosen.stderr
    assert "RESOURCE_SHARE=quarter\n" in saved
    assert "CPU_SET=0-15\n" in saved
    assert again.returncode == 0, again.stderr
    assert "A quarter   (now)" in again.stdout
    assert "nothing changes" in again.stdout
    assert env.read_text() == saved


def test_another_amount_leaves_out_what_the_machine_cannot_hold(installation: Path) -> None:
    write_env(installation, SIZED_ENV)
    set_machine(installation, 16, 32)

    # Another amount, whose list has only three quarters and going back.
    result = run(installation, "bash", "setup.sh", "resize", answers="4\n1\n\nn\n")

    assert result.returncode == 0, result.stderr
    assert "1) Three quarters" in result.stdout
    assert "A quarter" not in result.stdout


def test_the_question_explains_turns_only_with_the_local_model(installation: Path) -> None:
    write_env(installation, SIZED_ENV)
    set_machine(installation, 64, 256)
    without = run(installation, "bash", "setup.sh", "resize", answers="\n\nn\n")
    write_env(
        installation,
        SIZED_ENV.replace("'[]'", '\'[{"provider":"ollama"}]\'') + "OLLAMA_MEM_LIMIT=7g\n",
    )
    with_model = run(installation, "bash", "setup.sh", "resize", answers="\n\nn\n")

    assert "take turns" not in without.stdout
    assert "take turns" in with_model.stdout
    assert "Each emotion analysis gets 12 cores." in with_model.stdout


def test_an_update_on_a_machine_that_lost_cores_names_the_fix(installation: Path) -> None:
    write_env(installation, SIZED_ENV.replace("CPU_SET=", "CPU_SET=0-15"))

    result = run(installation, "bash", "setup.sh")

    assert result.returncode == 1
    assert "./setup.sh resize" in result.stderr
