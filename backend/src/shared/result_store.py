import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

import pyarrow.parquet as pq

from src.shared.types import BatchResult, RunMetadata

_METADATA_FILE = "metadata.json"
_TEMPORARY_FILE = re.compile(r"(metadata\.json|part-\d+\.parquet)\.[0-9a-f]{32}\.tmp")


class RunMetadataMismatchError(ValueError):
    """The run directory holds a valid metadata.json that belongs to another run."""


class ParquetResultStore:
    """Saves each batch result as one Parquet file in a run directory, so a later run can resume.

    Assumes a single writer per run directory: save checks that no result exists and then
    publishes, so two concurrent writers could still overwrite each other's result.
    """

    def __init__(self, run_dir: Path, metadata: RunMetadata) -> None:
        """Resume the run in run_dir if its metadata matches, or start a new run there.

        Resuming removes the temporary files that an interrupted publish left behind.

        Raises:
            RunMetadataMismatchError: If metadata.json is valid but differs.
            ValueError: If metadata.json is invalid, or run_dir has files but no metadata.json.
        """
        run_dir.mkdir(parents=True, exist_ok=True)
        self._run_dir = run_dir
        stored = read_run_metadata(run_dir)
        if stored is not None:
            if stored != metadata:
                raise RunMetadataMismatchError(
                    f"{run_dir} belongs to another run: {stored!r}, not {metadata!r}"
                )
            # Safe only with a single writer: another writer's in-progress file matches too.
            for path in run_dir.iterdir():
                if _TEMPORARY_FILE.fullmatch(path.name):
                    path.unlink()
            return
        # Without metadata.json nothing proves that existing files belong to this run, so only
        # temporary files left by an interrupted publish are allowed.
        unexpected = sorted(
            path.name for path in run_dir.iterdir() if not _TEMPORARY_FILE.fullmatch(path.name)
        )
        if unexpected:
            raise ValueError(f"{run_dir} has files but no {_METADATA_FILE}: {unexpected}")
        _publish(
            run_dir / _METADATA_FILE, lambda file: file.write(metadata.model_dump_json().encode())
        )

    def is_complete(self, index: int) -> bool:
        """Return whether the batch has a published result file."""
        return self._part_path(index).is_file()

    def save(self, result: BatchResult) -> None:
        """Publish the result atomically; raises FileExistsError if the batch already has one."""
        if self.is_complete(result.index):
            raise FileExistsError(f"batch {result.index} already has a result in {self._run_dir}")
        _publish(self._part_path(result.index), lambda file: pq.write_table(result.table, file))

    def _part_path(self, index: int) -> Path:
        return self._run_dir / f"part-{index:05d}.parquet"


def read_run_metadata(run_dir: Path) -> RunMetadata | None:
    """Return the metadata of the run in run_dir, or None if no run has started there.

    Raises:
        ValidationError: If metadata.json is invalid.
    """
    metadata_path = run_dir / _METADATA_FILE
    if not metadata_path.exists():
        return None
    return RunMetadata.model_validate_json(metadata_path.read_bytes())


def _publish(path: Path, write: Callable[[BinaryIO], object]) -> None:
    temporary = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        with open(temporary, "xb") as file:
            write(file)
            file.flush()
            # os.replace already protects against process crashes. fsync only lowers the risk of
            # a published but empty file after a power loss; the directory is not synced.
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
