"""What nvidia-smi says about the job's GPU while a measurement runs."""

import os
import shutil
import statistics
import subprocess
from collections.abc import Iterable
from types import TracebackType
from typing import Self

QUERY = "--query-gpu=name,memory.used,utilization.gpu"


def numbers(values: Iterable[str]) -> list[int]:
    """The numeric ones: nvidia-smi writes [N/A] for what a card or a slice of one cannot tell."""
    return [int(value) for value in values if value.isdecimal()]


class GpuMonitor:
    """Samples the job's first GPU once a second inside the ``with`` block; ``summary`` is for after."""

    def __enter__(self) -> Self:
        # nvidia-smi ignores the variable, and card 0 may be another job's.
        gpu = os.environ.get("CUDA_VISIBLE_DEVICES", "0").split(",")[0]
        self._process = (
            subprocess.Popen(
                ["nvidia-smi", QUERY, "--format=csv,noheader,nounits", f"--id={gpu}", "--loop=1"],
                stdout=subprocess.PIPE,
                text=True,
            )
            if shutil.which("nvidia-smi")
            else None
        )
        self._output = ""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._process is not None:
            self._process.terminate()
            self._output, _ = self._process.communicate()

    def summary(self) -> dict[str, object]:
        """The GPU's name, highest memory use and mean utilization; empty without a GPU."""
        samples = [line.split(", ") for line in self._output.splitlines() if line.count(", ") == 2]
        if not samples:
            return {}
        names, memory, used = zip(*samples, strict=True)
        summary: dict[str, object] = {"gpu": names[0]}
        if numbers(memory):
            summary["gpu_memory_mib"] = max(numbers(memory))
        if numbers(used):
            summary["gpu_utilization"] = round(statistics.mean(numbers(used)))
        return summary
