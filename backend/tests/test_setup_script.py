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
    shutil.copy(REPO_ROOT / "docker-compose.yml", root)
    shutil.copy(REPO_ROOT / "infra" / "deploy.sh", root / "infra")
    shutil.copy(REPO_ROOT / "infra" / "sizing.sh", root / "infra")
    shutil.copy(REPO_ROOT / "infra" / "gpu-memory.sh", root / "infra")
    shutil.copy(REPO_ROOT / "infra" / "app-version.sh", root / "infra")
    commands = tmp_path / "bin"
    commands.mkdir()
    for name, script in {
        "docker": FAKE_DOCKER,
        "git": FAKE_GIT,
        # No GPU, also when the machine that runs the tests has one.
        "nvidia-smi": "#!/bin/sh\nexit 1\n",
    }.items():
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
OLLAMA_GPU=no
OLLAMA_NUM_PARALLEL=1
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


def test_the_question_explains_sharing_only_with_the_local_model(installation: Path) -> None:
    write_env(installation, SIZED_ENV)
    set_machine(installation, 64, 256)
    without = run(installation, "bash", "setup.sh", "resize", answers="\n\nn\n")
    write_env(
        installation,
        SIZED_ENV.replace("'[]'", '\'[{"provider":"ollama"}]\'') + "OLLAMA_MEM_LIMIT=7g\n",
    )
    with_model = run(installation, "bash", "setup.sh", "resize", answers="\n\nn\n")

    assert "local model" not in without.stdout
    assert "share it" in with_model.stdout
    assert "Each emotion analysis gets 12 cores." in with_model.stdout


def test_an_update_on_a_machine_that_lost_cores_names_the_fix(installation: Path) -> None:
    write_env(installation, SIZED_ENV.replace("CPU_SET=", "CPU_SET=0-15"))

    result = run(installation, "bash", "setup.sh")

    assert result.returncode == 1
    assert "./setup.sh resize" in result.stderr


LOCAL_MODEL_ENV = SIZED_ENV.replace("'[]'", '\'[{"provider":"ollama"}]\'') + "OLLAMA_MEM_LIMIT=7g\n"


def set_gpu(root: Path, docker_answer: str) -> None:
    """Give the machine an NVIDIA GPU; ``docker_answer`` is what a container with it does."""
    commands = root.parent / "bin"
    (commands / "nvidia-smi").write_text("#!/bin/sh\necho 'GPU 0: Example'\n")
    docker = commands / "docker"
    log = root.parent / "docker.log"
    docker.write_text(
        docker.read_text().replace(
            'case "$*" in',
            f'echo "$*" >> {log}\ncase "$*" in\n    "run --rm --gpus all "*) {docker_answer} ;;',
        )
    )


def test_resize_moves_the_local_model_to_the_gpu_and_updates_start_it_there(
    installation: Path,
) -> None:
    env = write_env(installation, LOCAL_MODEL_ENV)
    set_machine(installation, 64, 256)
    set_gpu(installation, "printf '8188, 8000\\n24564, 24100\\n'")

    # The share it has now, its summary, yes, no restart.
    resized = run(installation, "bash", "setup.sh", "resize", answers="\n\ny\nn\n")
    saved = env.read_text()
    updated = run(installation, "bash", "setup.sh")

    assert resized.returncode == 0, resized.stderr
    assert "an NVIDIA GPU with 24 GB" in resized.stdout
    assert "answers for 5 authors at a time and uses about 11 of its 24 GB" in resized.stdout
    assert "OLLAMA_GPU=yes\nOLLAMA_NUM_PARALLEL=5\n" in saved
    assert "SIZED_FOR='64 cores, 256 GiB, GPU 24 GiB'" in saved
    assert updated.returncode == 0, updated.stderr
    assert "This computer changed" not in updated.stdout
    started = re.search(
        r"^compose .* up .*$", (installation.parent / "docker.log").read_text(), re.M
    )
    assert started
    assert "-f docker-compose.gpu.yml" in started[0]


def test_a_gpu_that_docker_cannot_use_is_explained_and_not_used(installation: Path) -> None:
    env = write_env(installation, LOCAL_MODEL_ENV)
    # Docker 29's answer without the NVIDIA Container Toolkit.
    set_gpu(
        installation,
        "printf '%s\\n' 'docker: Error response from daemon: no known GPU vendor found' ''"
        " \"Run 'docker run --help' for more information\" >&2; exit 125",
    )

    result = run(installation, "bash", "setup.sh", "resize", answers="\n\n")

    assert result.returncode == 0, result.stderr
    assert (
        "cannot use it: docker: Error response from daemon: no known GPU vendor found\n"
        in result.stdout
    )
    assert "OLLAMA_GPU=no\n" in env.read_text()


def test_an_update_says_when_there_is_a_new_gpu(installation: Path) -> None:
    write_env(installation, LOCAL_MODEL_ENV)
    set_gpu(installation, "echo '24564, 24100'")

    result = run(installation, "bash", "setup.sh")

    assert result.returncode == 0, result.stderr
    assert "This computer changed" in result.stdout


def test_an_update_stops_when_the_gpu_in_use_no_longer_works(installation: Path) -> None:
    write_env(installation, LOCAL_MODEL_ENV.replace("OLLAMA_GPU=no", "OLLAMA_GPU=yes"))
    set_gpu(installation, "echo 'no devices found' >&2; exit 1")

    result = run(installation, "bash", "setup.sh")

    assert result.returncode == 1
    assert "no devices found" in result.stderr
    assert "./setup.sh resize" in result.stderr


def server_env(gpu: str) -> str:
    return (
        LOCAL_MODEL_ENV.replace("OLLAMA_GPU=no", f"OLLAMA_GPU={gpu}")
        + "POSTGRES_APP_PASSWORD=x\nAPI_KEYS_SECRET=x\nSITE_DOMAIN=x\nTLS_CERT_MODE=own\n"
        "TLS_CERT_DIR=x\nTLS_CERT_FILE=x\nTLS_KEY_FILE=x\nHEAVY_WORKER_MEM_LIMIT=6g\n"
    )


@pytest.mark.parametrize("gpu", ["yes", "no"])
def test_a_deploy_adds_the_gpu_only_when_it_is_on(installation: Path, gpu: str) -> None:
    write_env(installation, server_env(gpu))
    set_gpu(installation, "echo '24564, 24100'")
    chown_free = installation.parent / "bin" / "find"
    chown_free.write_text("#!/bin/sh\n")
    chown_free.chmod(0o755)

    result = run(installation, "bash", "infra/deploy.sh")

    assert result.returncode == 0, result.stderr
    log = (installation.parent / "docker.log").read_text()
    assert ("-f docker-compose.gpu.yml" in log) == (gpu == "yes")


def test_memory_that_other_programs_use_is_not_offered(installation: Path) -> None:
    env = write_env(installation, LOCAL_MODEL_ENV)
    set_gpu(installation, "echo '24564, 6100'")

    result = run(installation, "bash", "setup.sh", "resize", answers="\n\n")

    assert result.returncode == 0, result.stderr
    assert "The GPU has 6 of its 24 GB free, too little for it." in result.stdout
    assert "OLLAMA_GPU=no\n" in env.read_text()


def test_an_update_accepts_a_working_gpu_of_unknown_size(installation: Path) -> None:
    write_env(installation, LOCAL_MODEL_ENV.replace("OLLAMA_GPU=no", "OLLAMA_GPU=yes"))
    set_gpu(installation, "echo '[N/A], [N/A]'")

    result = run(installation, "bash", "setup.sh")

    assert result.returncode == 0, result.stderr


def test_a_deploy_stops_before_it_replaces_anything_when_the_gpu_is_gone(
    installation: Path,
) -> None:
    write_env(installation, server_env(gpu="yes"))
    set_gpu(installation, "echo 'no devices found' >&2; exit 1")

    result = run(installation, "bash", "infra/deploy.sh")

    assert result.returncode == 1
    assert "no devices found" in result.stderr
    assert "compose" not in (installation.parent / "docker.log").read_text()


@pytest.mark.parametrize(
    ("loaded", "requests"),
    [
        # 5 GB are free, and the system's model holds 9 of the rest.
        ("echo 'llama3.1:8b abc 9.7 GB 100% GPU 8192 4 minutes'", 5),
        # Mostly on the processor: only 4 GB of it are on the GPU.
        ("echo 'llama3.1:8b abc 9.7 GB 55%/45% CPU/GPU 8192 4 minutes'", 2),
        # Not loaded now, so the rest belongs to other programs.
        (":", 1),
    ],
)
def test_a_second_resize_counts_only_its_own_model_as_free(
    installation: Path, loaded: str, requests: int
) -> None:
    env = write_env(
        installation,
        LOCAL_MODEL_ENV.replace("GPU=no", "GPU=yes").replace("PARALLEL=1", "PARALLEL=4"),
    )
    set_machine(installation, 64, 256)
    set_gpu(installation, "echo '24564, 5120'")
    docker = installation.parent / "bin" / "docker"
    docker.write_text(
        docker.read_text().replace(
            'case "$*" in\n', f'case "$*" in\n *"ollama ps") {loaded} ;;\n', 1
        )
    )

    result = run(installation, "bash", "setup.sh", "resize", answers="\n\ny\nn\n")

    assert result.returncode == 0, result.stderr
    assert f"OLLAMA_NUM_PARALLEL={requests}\n" in env.read_text()


def test_resize_promises_one_request_with_several_local_models(installation: Path) -> None:
    models = '[{"provider":"ollama","model":"a"},{"provider": "ollama","model":"b"}]'
    env = write_env(installation, LOCAL_MODEL_ENV.replace('[{"provider":"ollama"}]', models))
    set_machine(installation, 64, 256)
    set_gpu(installation, "echo '24564, 24100'")

    result = run(installation, "bash", "setup.sh", "resize", answers="\n\ny\nn\n")

    assert result.returncode == 0, result.stderr
    assert "runs on the GPU, answers for 1 author at a time" in result.stdout
    assert "OLLAMA_GPU=yes\nOLLAMA_NUM_PARALLEL=1\n" in env.read_text()


def test_a_busy_larger_gpu_does_not_hide_the_one_that_gets_the_model(installation: Path) -> None:
    env = write_env(installation, LOCAL_MODEL_ENV)
    set_machine(installation, 64, 256)
    set_gpu(installation, "printf '24564, 2000\\n12288, 12000\\n'")

    result = run(installation, "bash", "setup.sh", "resize", answers="\n\ny\nn\n")

    assert result.returncode == 0, result.stderr
    assert "uses about 11 of its 12 GB" in result.stdout
    # The largest, so an update does not see a change when the busy one is free again.
    assert "GPU 24 GiB'" in env.read_text()
