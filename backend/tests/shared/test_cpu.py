import os
from pathlib import Path

import pytest

from src.shared import cpu


@pytest.mark.parametrize(
    ("pinned_to", "cpu_max", "limit"),
    [
        (16, None, None),
        (16, "max 100000", None),
        (16, "400000 100000", 4),
        # A part of a core counts as a whole one.
        (16, "250000 100000", 3),
        (16, "50000 100000", 1),
        # A quota larger than the machine limits nothing.
        (16, "6400000 100000", None),
        (8, "max 100000", 8),
        (8, "1200000 100000", 8),
        (8, "400000 100000", 4),
    ],
)
def test_the_limit_is_the_smaller_of_the_quota_and_the_pinned_cores(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    pinned_to: int,
    cpu_max: str | None,
    limit: int | None,
) -> None:
    file = tmp_path / "cpu.max"
    if cpu_max is not None:
        file.write_text(f"{cpu_max}\n")
    monkeypatch.setattr(cpu, "_CPU_MAX", file)
    monkeypatch.setattr(os, "cpu_count", lambda: 16)
    monkeypatch.setattr(os, "sched_getaffinity", lambda _: set(range(pinned_to)), raising=False)

    assert cpu.container_cpu_limit() == limit
