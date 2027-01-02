from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict

from src.accounts.models import User
from src.clients.llm.registry import provider_label
from src.clients.llm.types import ModelPrice
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.jobs.types import TimedAttempt
from src.shared.types import SelectionCount


class JobProgress(BaseModel):
    done: int
    # None until the handler knows how many batches the run has.
    total: int | None


class JobError(BaseModel):
    code: str
    message: str


class JobRequester(BaseModel):
    user_id: int
    full_name: str


class JobOut(BaseModel):
    id: int
    project_id: int
    type: str
    # The stored title, or for a run without one its type, e.g. "Emotion analysis".
    title: str
    params: dict[str, Any]
    status: JobStatus
    progress: JobProgress
    error: JobError | None
    requested_by: JobRequester
    # Starts at 1 and goes up on every resume.
    attempt: int
    created_at: datetime
    # When the job last became queued: on creation and on every resume.
    queued_at: datetime
    # When the job first started; a resume does not change it.
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def from_job(cls, job: Job, requester: User) -> Self:
        if job.project_id is None:
            raise ValueError(f"Job {job.id} is a system job, which no project endpoint returns")
        error = None
        if job.error_code is not None and job.error_message is not None:
            error = JobError(code=job.error_code, message=job.error_message)
        return cls(
            id=job.id,
            project_id=job.project_id,
            type=job.type,
            title=job.title or job.type.replace("_", " ").capitalize(),
            params=job.params,
            status=JobStatus(job.status),
            progress=JobProgress(done=job.progress_done, total=job.progress_total),
            error=error,
            requested_by=JobRequester(user_id=requester.id, full_name=requester.full_name),
            attempt=job.attempt,
            created_at=job.created_at,
            queued_at=job.queued_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class JobListItemOut(JobOut):
    """One job in a list, with what an analysis run recorded it reads."""

    # None until the run starts, for a run from before runs recorded it, and for any other job.
    selection: SelectionCount | None = None

    @classmethod
    def from_job_and_selection(
        cls, job: Job, requester: User, selection: SelectionCount | None
    ) -> Self:
        return cls(**JobOut.from_job(job, requester).model_dump(), selection=selection)


class JobAttemptOut(BaseModel):
    attempt: int
    queued_at: datetime
    # None for an attempt that has not started, or that ended while still queued.
    started_at: datetime | None
    # For an interrupted attempt, its last sign of life.
    ended_at: datetime | None
    # The job status the attempt ended in; None while it is queued or running.
    outcome: JobStatus | None
    # The LLM provider this attempt asked, as users see it; None if it asked none.
    provider_label: str | None
    # Batches already done when the attempt began its first new one; None before that, or if
    # unknown.
    batches_at_start: int | None
    # Since that first new batch began, without the time spent skipping saved batches; None
    # before it, or if unknown. For the rate of the batches this attempt processed.
    processing_seconds: float | None
    # Up to now for a running attempt, on the server's clock.
    running_seconds: int

    @classmethod
    def from_attempt(cls, timed: TimedAttempt) -> Self:
        attempt, processed_for = timed.attempt, timed.processed_for
        return cls(
            attempt=attempt.attempt,
            queued_at=attempt.queued_at,
            started_at=attempt.started_at,
            ended_at=attempt.ended_at,
            outcome=None if attempt.outcome is None else JobStatus(attempt.outcome),
            provider_label=(
                None if attempt.llm_provider is None else provider_label(attempt.llm_provider)
            ),
            batches_at_start=attempt.batches_at_start,
            processing_seconds=None if processed_for is None else processed_for.total_seconds(),
            running_seconds=int(timed.ran_for.total_seconds()),
        )


class ResumeJobIn(BaseModel):
    """What to resume a run with: one of its resume options."""

    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str


class ResumeOptionOut(BaseModel):
    """One provider the run may resume with. Every option is the model the run started with."""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_label: str
    model: str
    label: str
    price: ModelPrice
    sends_posts_out: bool
    # The run then uses the account of the user who resumes it.
    needs_own_key: bool
    # As for the models a run starts with; None when it is ready, like the reason in words.
    unavailable_code: Literal["missing_key", "not_ready"] | None
    unavailable_reason: str | None
    # What the last attempt used, which a resume without a choice keeps.
    is_current: bool


class RunParameterOut(BaseModel):
    label: str
    value: str


class JobDetailOut(JobOut):
    """One job with the history of its attempts."""

    # Oldest first. A job from before attempts were recorded has only its latest ones.
    attempts: list[JobAttemptOut]
    # The sum of the attempts, without the time between them.
    running_seconds: int
    # Whether the current user may delete the job in its current status.
    can_delete: bool
    # The job type's own parameters in words, in order, without the ones every analysis takes.
    # None for a type that words none: show its params as stored.
    own_parameters: list[RunParameterOut] | None

    @classmethod
    def from_job_and_attempts(
        cls,
        job: Job,
        requester: User,
        attempts: list[TimedAttempt],
        *,
        can_delete: bool,
        own_parameters: list[tuple[str, str]] | None,
    ) -> Self:
        out = [JobAttemptOut.from_attempt(timed) for timed in attempts]
        return cls(
            **JobOut.from_job(job, requester).model_dump(),
            attempts=out,
            running_seconds=sum(attempt.running_seconds for attempt in out),
            can_delete=can_delete,
            own_parameters=(
                None
                if own_parameters is None
                else [RunParameterOut(label=label, value=value) for label, value in own_parameters]
            ),
        )
