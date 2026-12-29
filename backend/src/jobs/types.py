from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from src.clients.llm.types import ModelPrice
from src.jobs.models import Job, JobAttempt
from src.shared.types import ReportProgress, RunMetadata


class LLMChoice(BaseModel):
    """A model at one provider, by the provider's registered name and its name for the model."""

    model_config = ConfigDict(frozen=True)

    provider: str
    model: str


class ResumeOption(LLMChoice):
    """One provider a run may resume with, for the user who asks."""

    provider_label: str
    label: str
    price: ModelPrice
    sends_posts_out: bool
    # The run then uses the account of the user who resumes it.
    needs_own_key: bool
    # As in the list of models a run starts with: None when it is ready.
    unavailable_code: Literal["missing_key", "not_ready"] | None
    unavailable_reason: str | None
    # What the last attempt used.
    is_current: bool


class SystemJobContext(BaseModel):
    """What ``run_job`` passes to the handler of a system job, which has no project."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    job_id: int
    params: dict[str, Any]
    # report_progress(done, total): batches finished, and the total once known. Handlers
    # call it after every batch, by passing it to run_pipeline as on_batch_done. It raises
    # JobSupersededError, which they must not catch, when the job was cancelled or this
    # worker may no longer write results, so the worker stops before its next batch.
    # starts_new_batches marks where the attempt's own batches begin, for the time left.
    report_progress: ReportProgress


class JobContext(SystemJobContext):
    """What ``run_job`` passes to the handler of a project's job."""

    project_id: int
    # The user who started or resumed this attempt; it uses their API keys.
    requested_by: int
    # What this attempt asks; None for a job type without an LLM, and for an attempt from before
    # this was recorded, which asks what the params say.
    llm: LLMChoice | None = None
    # The ParquetResultStore directory; the same on every attempt, so a resume finds it.
    run_dir: Path


class FinishedRun(BaseModel):
    """A succeeded analysis run: its job, and where its results and its dataset are."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    job: Job
    metadata: RunMetadata
    run_dir: Path
    dataset_dir: Path


class TimedAttempt(BaseModel):
    """An attempt of a job, and how long it has run by the database's clock."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    attempt: JobAttempt
    # Zero for one that never started.
    ran_for: timedelta
    # Since its first new batch began; None before that, or if it is unknown.
    processed_for: timedelta | None
