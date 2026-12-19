from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.clients.postgres import Base
from src.jobs.constants import ERROR_CODE_MAX_LENGTH, JOB_TYPE_MAX_LENGTH, JobStatus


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
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Written by the running worker every HEARTBEAT_INTERVAL; null until the first run starts.
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
