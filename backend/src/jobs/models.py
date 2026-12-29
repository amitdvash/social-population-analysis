from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.clients.postgres import Base
from src.jobs.constants import (
    ENDED_JOB_STATUSES,
    ERROR_CODE_MAX_LENGTH,
    JOB_TITLE_MAX_LENGTH,
    JOB_TYPE_MAX_LENGTH,
    JobStatus,
)


class Job(Base):
    """One background run of a job type: on a project's data, or a system job.

    A system job (a feature's setup, src/features) belongs to no project and no user.
    """

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(status.value) for status in JobStatus)})", name="status"
        ),
        CheckConstraint("(project_id IS NULL) = (requested_by IS NULL)", name="system_job"),
        Index("ix_jobs_project_id_created_at", "project_id", "created_at"),
    )
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"))
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # No check constraint, so a new job type needs no migration; enqueue checks the registry.
    type: Mapped[str] = mapped_column(String(JOB_TYPE_MAX_LENGTH))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # A snapshot from when the run started. Null for system jobs and for older runs.
    title: Mapped[str | None] = mapped_column(String(JOB_TITLE_MAX_LENGTH))
    status: Mapped[str] = mapped_column(String(20))
    # Every transition matches on it, so a worker from an earlier attempt changes nothing.
    attempt: Mapped[int] = mapped_column(server_default="1")
    progress_done: Mapped[int] = mapped_column(server_default="0")
    # Unknown until the handler knows how many batches the run has.
    progress_total: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String(ERROR_CODE_MAX_LENGTH))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Also set on every resume.
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # The first attempt that ran; each attempt's own start is in job_attempts.
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Written by the running worker every HEARTBEAT_INTERVAL; null until the first run starts.
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobAttempt(Base):
    """One attempt of a job: the first run, or one resume.

    ``JobDAO`` writes it in the transaction of the job's own transition.
    """

    __tablename__ = "job_attempts"
    __table_args__ = (
        CheckConstraint(
            f"outcome IN ({', '.join(repr(status.value) for status in ENDED_JOB_STATUSES)})",
            name="outcome",
        ),
    )

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    attempt: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    # Who started or resumed the job, so an attempt runs with their own API keys. Null for a
    # system job, and for an attempt from before this column.
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # The LLM this attempt asks; the job's params keep what the run started with. Null for a job
    # type without one.
    llm_provider: Mapped[str | None] = mapped_column(Text)
    llm_model: Mapped[str | None] = mapped_column(Text)
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The last heartbeat of an interrupted attempt; the job's finished_at for any other.
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The JobStatus the attempt ended in; null while it is queued or running.
    outcome: Mapped[str | None] = mapped_column(String(20))
    # The job's progress_done, and the time, when the attempt began its first new batch, after
    # skipping the saved ones: its rate counts only its own batches. Null before that, and if
    # unknown.
    batches_at_start: Mapped[int | None]
    first_batch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
