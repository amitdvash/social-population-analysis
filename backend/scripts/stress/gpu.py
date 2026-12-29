"""What nvidia-smi says about the job's GPU while a measurement runs."""

import shutil
import statistics
import subprocess
from types import TracebackType
from typing import Self

QUERY = "--query-gpu=name,memory.used,utilization.gpu"


class GpuMonitor:
    """Samples the first GPU once a second inside the ``with`` block; ``summary`` is for after."""

    def __enter__(self) -> Self:
        self._process = (
            subprocess.Popen(
                ["nvidia-smi", QUERY, "--format=csv,noheader,nounits", "--id=0", "--loop=1"],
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
        return {
            "gpu": samples[0][0],
            "gpu_memory_mib": max(int(memory) for _, memory, _ in samples),
            "gpu_utilization": round(statistics.mean(int(used) for _, _, used in samples)),
        }
