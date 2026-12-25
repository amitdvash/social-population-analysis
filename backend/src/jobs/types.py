from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from src.jobs.models import Job
from src.shared.types import RunMetadata


class SystemJobContext(BaseModel):
    """What ``run_job`` passes to the handler of a system job, which has no project."""

    model_config = ConfigDict(frozen=True)

    job_id: int
    params: dict[str, Any]
    # report_progress(done, total): batches finished, and the total once known. Handlers
    # call it after every batch, by passing it to run_pipeline as on_batch_done. It raises
    # JobSupersededError, which they must not catch, when the job was cancelled or this
    # worker may no longer write results, so the worker stops before its next batch.
    report_progress: Callable[[int, int | None], None]


class JobContext(SystemJobContext):
    """What ``run_job`` passes to the handler of a project's job."""

    project_id: int
    # The ParquetResultStore directory; the same on every attempt, so a resume finds it.
    run_dir: Path


class FinishedRun(BaseModel):
    """A succeeded analysis run: its job, and where its results and its dataset are."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    job: Job
    metadata: RunMetadata
    run_dir: Path
    dataset_dir: Path
