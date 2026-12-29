"""What the container was given, so one image fits Docker Compose, Kubernetes and a cluster job."""

import os
from pathlib import Path

# cgroup v2: "<quota> <period>" in microseconds, or "max <period>" without a limit.
_CPU_MAX = Path("/sys/fs/cgroup/cpu.max")


def container_cpu_limit() -> int | None:
    """Return how many cores this process may use, or None if it may use the whole machine.

    The smaller of the CPU quota, rounded up, and the cores the process is pinned to.
    """
    total = os.cpu_count() or 1
    allowed = total
    # Missing on Windows and macOS, where the app runs only in development.
    if hasattr(os, "sched_getaffinity"):
        allowed = len(os.sched_getaffinity(0))
    if _CPU_MAX.is_file():
        quota, period = _CPU_MAX.read_text().split()
        if quota != "max":
            allowed = min(allowed, -(-int(quota) // int(period)))
    return allowed if allowed < total else None
