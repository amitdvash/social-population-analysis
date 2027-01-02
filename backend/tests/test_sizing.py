"""infra/sizing.sh, which divides a machine among the parts (docs/adr/resource-sizing.md)."""

import subprocess
import sys

import pytest

from src.config import REPO_ROOT, Settings

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="runs bash scripts")

LOCAL_MODEL_GIB = 7


def size(
    cores: int,
    gib: int,
    local_model: int,
    share: str,
    people: int = 5,
    gpu: int = 0,
    models: int = 1,
) -> dict[str, str]:
    result = subprocess.run(
        ["bash", str(REPO_ROOT / "infra" / "sizing.sh")]
        + [str(cores), str(gib), str(local_model), share, str(people), str(gpu), str(models)],
        capture_output=True,
        text=True,
        check=True,
    )
    return dict(line.split("=", 1) for line in result.stdout.splitlines())


@pytest.mark.parametrize(
    ("cores", "gib", "share", "light", "heavy", "threads", "cpu_set", "used_gib"),
    [
        (16, 32, "most", 10, 2, 7, "", 28),
        (16, 32, "small", 2, 1, 6, "0-7", 18),
        (64, 256, "most", 10, 5, 12, "", 46),
        (64, 256, "balanced", 10, 4, 7, "0-31", 40),
        (64, 256, "small", 2, 1, 6, "0-7", 18),
        (128, 512, "most", 10, 5, 25, "", 46),
        (128, 512, "balanced", 10, 5, 12, "0-63", 46),
    ],
)
def test_the_sizes_of_the_design(
    cores: int,
    gib: int,
    share: str,
    light: int,
    heavy: int,
    threads: int,
    cpu_set: str,
    used_gib: int,
) -> None:
    assert size(cores, gib, LOCAL_MODEL_GIB, share) == {
        "LIGHT_WORKERS": str(light),
        "HEAVY_WORKERS": str(heavy),
        "HEAVY_WORKER_MEM_LIMIT": "6g",
        "OMP_NUM_THREADS": str(threads),
        "OLLAMA_NUM_THREADS": str({"most": 0, "balanced": cores // 2 - 2, "small": 6}[share]),
        "OLLAMA_GPU": "no",
        "OLLAMA_NUM_PARALLEL": "1",
        "POSTGRES_MAX_CONNECTIONS": "100",
        "CPU_SET": cpu_set,
        "USED_CORES": str({"most": cores, "balanced": cores // 2, "small": 8}[share]),
        "USED_GIB": str(used_gib),
        "USED_GPU_GIB": "0",
        "FITS": "yes",
    }


@pytest.mark.parametrize(
    ("cores", "gib", "share"),
    [
        # With the local model the parts need 18 GiB.
        (8, 15, "most"),
        (16, 32, "balanced"),
        # Half of 6 cores is too few.
        (6, 64, "balanced"),
        (12, 256, "quarter"),
        (64, 71, "quarter"),
    ],
)
def test_a_share_too_small_for_every_part_says_so_and_keeps_the_minimums(
    cores: int, gib: int, share: str
) -> None:
    sizes = size(cores, gib, LOCAL_MODEL_GIB, share)

    assert sizes["FITS"] == "no"
    assert int(sizes["LIGHT_WORKERS"]) >= 2
    assert int(sizes["HEAVY_WORKERS"]) == 1
    assert sizes["HEAVY_WORKER_MEM_LIMIT"] == "6g"


def test_a_tiny_machine_gets_a_smaller_heavy_worker() -> None:
    sizes = size(2, 7, 0, "most")

    assert sizes["HEAVY_WORKER_MEM_LIMIT"] == "3g"
    assert sizes["OMP_NUM_THREADS"] == "1"
    assert sizes["FITS"] == "no"


@pytest.mark.parametrize("share", ["most", "three-quarters", "balanced", "quarter", "small"])
@pytest.mark.parametrize("cores", [4, 16, 64, 128])
@pytest.mark.parametrize("gib", [18, 23, 24, 29, 37, 64, 512])
@pytest.mark.parametrize("people", [5, 50])
def test_no_part_gets_more_than_the_share_or_the_need(
    share: str, cores: int, gib: int, people: int
) -> None:
    sizes = size(cores, gib, LOCAL_MODEL_GIB, share, people)

    assert int(sizes["LIGHT_WORKERS"]) <= people * 2
    assert int(sizes["HEAVY_WORKERS"]) <= people
    if sizes["FITS"] == "yes":
        quarters = {"three-quarters": 3, "balanced": 2, "quarter": 1}.get(share, 4)
        assert int(sizes["USED_GIB"]) <= gib * quarters // 4
        assert int(sizes["USED_CORES"]) <= cores * quarters // 4
        used = int(sizes["HEAVY_WORKERS"]) * int(sizes["OMP_NUM_THREADS"])
        assert used <= int(sizes["USED_CORES"]) - 2


@pytest.mark.parametrize("cores", [4, 6, 8, 10, 12, 15, 16, 64])
def test_small_never_takes_more_cores_than_balanced(cores: int) -> None:
    small, balanced = (size(cores, 64, 0, share) for share in ("small", "balanced"))

    if balanced["FITS"] == "yes":
        assert int(small["USED_CORES"]) <= int(balanced["USED_CORES"])
        assert int(small["USED_GIB"]) <= int(balanced["USED_GIB"])


@pytest.mark.parametrize(
    ("gpu", "model", "share", "people", "parallel", "used"),
    [
        (8, 7, "most", 5, 1, 7),
        (12, 7, "most", 5, 5, 11),
        # Half of it holds the model and two more contexts.
        (18, 7, "balanced", 5, 3, 9),
        # Never less than the model itself.
        (8, 7, "balanced", 5, 1, 7),
        (24, 7, "small", 5, 1, 7),
        (80, 7, "most", 50, 16, 22),
        # A larger model needs more memory for each request.
        (80, 48, "most", 5, 5, 76),
    ],
)
def test_the_local_model_answers_as_many_requests_as_the_gpu_holds(
    gpu: int, model: int, share: str, people: int, parallel: int, used: int
) -> None:
    sizes = size(64, 256, model, share, people, gpu)

    assert sizes["OLLAMA_GPU"] == "yes"
    assert sizes["OLLAMA_NUM_PARALLEL"] == str(parallel)
    assert sizes["USED_GPU_GIB"] == str(used)


def test_several_local_models_share_the_gpu_with_one_request_at_a_time() -> None:
    sizes = size(64, 256, 7, "most", 5, 24, models=2)

    assert (sizes["OLLAMA_GPU"], sizes["OLLAMA_NUM_PARALLEL"]) == ("yes", "1")
    assert sizes["USED_GPU_GIB"] == "7"


@pytest.mark.parametrize(("gpu", "model"), [(0, 7), (7, 7), (24, 24), (24, 0)])
def test_a_gpu_that_cannot_hold_the_model_changes_nothing(gpu: int, model: int) -> None:
    assert size(64, 256, model, "most", 5, gpu) == size(64, 256, model, "most", 5, 0)


def test_many_workers_get_enough_database_connections() -> None:
    sizes = size(64, 256, LOCAL_MODEL_GIB, "most", 50)

    assert (sizes["LIGHT_WORKERS"], sizes["HEAVY_WORKERS"]) == ("100", "8")
    assert sizes["POSTGRES_MAX_CONNECTIONS"] == str(40 + 108 * 3)


def test_the_runs_of_a_person_match_the_apps_default() -> None:
    assert Settings.model_fields["max_active_jobs_per_user"].default == 2
