from collections.abc import Sequence
from datetime import timedelta
from typing import Any, Literal

from sqlalchemy import Interval, and_, case, delete, func, or_, select, type_coerce, update

from src.accounts.models import User
from src.jobs.constants import (
    ACTIVE_JOB_STATUSES,
    ENDED_JOB_STATUSES,
    RESUMABLE_QUEUED_AFTER,
    STALE_AFTER,
    JobStatus,
)
from src.jobs.models import Job, JobAttempt
from src.jobs.types import LLMChoice, TimedAttempt
from src.shared.dao import BaseDAO

# For a job that ended: its worker cleared the heartbeat when it exited, or died. Until then
# it may still write to the run directory (ADR 0003: one writer per run directory).
_WORKER_HAS_EXITED = or_(Job.heartbeat_at.is_(None), Job.heartbeat_at < func.now() - STALE_AFTER)


class JobDAO(BaseDAO[Job]):
    model = Job

    def create(self, row: Job, llm: LLMChoice | None = None) -> Job:
        """Add the job and its first attempt, which asks this LLM, and flush."""
        job = super().create(row)
        self._add_attempt(job, job.requested_by, llm)
        return job

    def get_in_project(self, project_id: int, job_id: int) -> tuple[Job, User] | None:
        """Return the job and the user who requested it, if the job is in this project."""
        row = self.session.execute(
            select(Job, User)
            .join(User, User.id == Job.requested_by)
            .where(Job.id == job_id, Job.project_id == project_id)
        ).one_or_none()
        return None if row is None else (row[0], row[1])

    def lock_in_project(self, project_id: int, job_id: int) -> tuple[Job, bool] | None:
        """Return the project's job and whether its worker has exited, and lock the job's row.

        The lock holds until the transaction ends. Whether the worker has exited is meaningful
        only for a job that ended.
        """
        row = self.session.execute(
            select(Job, _WORKER_HAS_EXITED)
            .where(Job.id == job_id, Job.project_id == project_id)
            .with_for_update()
            # Values read before the lock wait would otherwise stay on an already loaded row.
            .execution_options(populate_existing=True)
        ).one_or_none()
        return None if row is None else (row[0], row[1])

    def delete(self, job: Job) -> None:
        """Delete the job and its attempts, and flush."""
        self.session.execute(delete(JobAttempt).where(JobAttempt.job_id == job.id))
        self.session.delete(job)
        self.session.flush()

    def list_in_project(
        self,
        project_id: int,
        statuses: Sequence[JobStatus] | None,
        page: int,
        page_size: int,
        job_type: str | None = None,
    ) -> tuple[list[tuple[Job, User]], int]:
        """Return one page of the project's jobs with their requesters, newest first, and the total.

        Args:
            statuses: Only jobs in any of these statuses; every status if None.
            job_type: Only jobs of this type; every type if None.
        """
        conditions = [Job.project_id == project_id]
        if job_type is not None:
            conditions.append(Job.type == job_type)
        if statuses is not None:
            conditions.append(Job.status.in_(statuses))
        total = self.session.execute(
            select(func.count()).select_from(Job).where(*conditions)
        ).scalar_one()
        rows = self.session.execute(
            select(Job, User)
            .join(User, User.id == Job.requested_by)
            .where(*conditions)
            .order_by(Job.created_at.desc(), Job.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return [(job, user) for job, user in rows], total

    def count_active_for_user(self, user_id: int) -> int:
        """Count the user's jobs that are queued or running, in every project."""
        return self.session.execute(
            select(func.count())
            .select_from(Job)
            .where(
                Job.requested_by == user_id,
                Job.status.in_(ACTIVE_JOB_STATUSES),
            )
        ).scalar_one()

    def latest_system_job(self, job_type: str) -> Job | None:
        """Return the newest job of this type that belongs to no project."""
        return self.session.scalars(
            select(Job)
            .where(Job.type == job_type, Job.project_id.is_(None))
            .order_by(Job.created_at.desc(), Job.id.desc())
            .limit(1)
        ).first()

    def update_if(
        self, job_id: int, attempt: int, status: JobStatus, values: dict[str, Any]
    ) -> Job | None:
        """Set ``values`` only if the job is still at this status and attempt.

        Returns the updated job, or None if no row matched: another worker, or a newer
        attempt, got there first, and the caller must stop.
        """
        return self.session.scalar(
            update(Job)
            .where(Job.id == job_id, Job.status == status, Job.attempt == attempt)
            .values(values)
            .returning(Job)
        )

    def end_if_active(
        self, job_id: int, status: Literal[JobStatus.CANCELLED, JobStatus.STOPPED]
    ) -> Job | None:
        """Mark the job cancelled or stopped if it is queued or running, at whatever attempt.

        Returns the updated job, or None if it is in any other state or another request
        moved it first.
        """
        job = self.session.scalar(
            update(Job)
            .where(Job.id == job_id, Job.status.in_(ACTIVE_JOB_STATUSES))
            .values(status=status, finished_at=func.now())
            .returning(Job)
        )
        if job is not None:
            self.end_attempts(job.id)
        return job

    def interrupt_stale(self, user_id: int | None = None) -> list[Job]:
        """Mark running jobs with no heartbeat for STALE_AFTER as interrupted and return them.

        Also ends any attempt left open by a job that ended: during a deploy, the previous
        version's worker can still end a job without writing its attempt.

        Args:
            user_id: Only this user's jobs; every user's if None.
        """
        statement = (
            update(Job)
            .where(Job.status == JobStatus.RUNNING, Job.heartbeat_at < func.now() - STALE_AFTER)
            .values(status=JobStatus.INTERRUPTED)
            .returning(Job)
        )
        if user_id is not None:
            statement = statement.where(Job.requested_by == user_id)
        interrupted = list(self.session.scalars(statement))
        self.end_attempts()
        return interrupted

    def requeue_if_resumable(
        self, job_id: int, attempt: int, user_id: int | None, llm: LLMChoice | None = None
    ) -> Job | None:
        """Move the job back to queued at the next attempt, if it is resumable at this attempt.

        Resumable: interrupted, failed, queued for over RESUMABLE_QUEUED_AFTER, or stopped once
        its worker has exited (no heartbeat), or has had none for STALE_AFTER (it died). Returns
        the updated job, or None if it is not resumable or another request moved it first.

        Args:
            user_id: Who resumes it; None for a system job.
            llm: What the new attempt asks; None for a job type without an LLM.
        """
        job = self.session.scalar(
            update(Job)
            .where(
                Job.id == job_id,
                Job.attempt == attempt,
                or_(
                    Job.status.in_([JobStatus.INTERRUPTED, JobStatus.FAILED]),
                    and_(Job.status == JobStatus.STOPPED, _WORKER_HAS_EXITED),
                    and_(
                        Job.status == JobStatus.QUEUED,
                        Job.queued_at < func.now() - RESUMABLE_QUEUED_AFTER,
                    ),
                ),
            )
            .values(
                status=JobStatus.QUEUED,
                attempt=Job.attempt + 1,
                error_code=None,
                error_message=None,
                finished_at=None,
                queued_at=func.now(),
                # The next attempt's worker writes its own; an old one would make a stop of
                # the queued attempt look like a worker still running.
                heartbeat_at=None,
            )
            .returning(Job)
        )
        if job is not None:
            # Callers run interrupt_stale first, which ends the attempt of every ended job, so an
            # attempt still open here was queued and never ran.
            self.session.execute(
                update(JobAttempt)
                .where(
                    JobAttempt.job_id == job_id,
                    JobAttempt.attempt == attempt,
                    JobAttempt.outcome.is_(None),
                )
                .values(outcome=JobStatus.INTERRUPTED, ended_at=func.now())
            )
            self._add_attempt(job, user_id, llm)
        return job

    def list_attempts(self, job_id: int) -> list[TimedAttempt]:
        """Return the job's attempts in order, each with how long it ran.

        A running attempt counts up to now, and one that never started counts zero.
        """
        ran_until = func.coalesce(JobAttempt.ended_at, func.now())
        rows = self.session.execute(
            select(
                JobAttempt,
                type_coerce(ran_until - JobAttempt.started_at, Interval),
                type_coerce(ran_until - JobAttempt.first_batch_at, Interval),
            )
            .where(JobAttempt.job_id == job_id)
            .order_by(JobAttempt.attempt)
        )
        return [
            TimedAttempt(
                attempt=attempt, ran_for=ran_for or timedelta(), processed_for=processed_for
            )
            for attempt, ran_for, processed_for in rows
        ]

    def get_attempt(self, job: Job) -> JobAttempt | None:
        """Return the job's current attempt; None for one from before attempts were recorded."""
        return self.session.get(JobAttempt, (job.id, job.attempt))

    def start_attempt(self, job: Job) -> None:
        """Record that the job's current attempt started, for a job just moved to running."""
        self.session.execute(
            update(JobAttempt)
            .where(JobAttempt.job_id == job.id, JobAttempt.attempt == job.attempt)
            .values(started_at=func.now())
        )

    def start_new_batches(self, job: Job) -> None:
        """Record that the job's current attempt begins its first new batch now."""
        self.session.execute(
            update(JobAttempt)
            .where(JobAttempt.job_id == job.id, JobAttempt.attempt == job.attempt)
            .values(batches_at_start=job.progress_done, first_batch_at=func.now())
        )

    def end_attempts(self, job_id: int | None = None) -> None:
        """Copy how and when a job ended to its current attempt, if that is still open.

        Args:
            job_id: Only this job; every job that ended if None.
        """
        statement = (
            update(JobAttempt)
            .where(
                JobAttempt.job_id == Job.id,
                JobAttempt.attempt == Job.attempt,
                JobAttempt.outcome.is_(None),
                Job.status.in_(ENDED_JOB_STATUSES),
            )
            .values(
                outcome=Job.status,
                # The previous version's worker writes a start only to the job. One before
                # this attempt was queued belongs to an earlier attempt.
                started_at=func.coalesce(
                    JobAttempt.started_at,
                    case((Job.started_at >= JobAttempt.queued_at, Job.started_at)),
                ),
                # An interrupted job has no finished_at: it ran until its last heartbeat.
                ended_at=func.coalesce(Job.finished_at, Job.heartbeat_at),
            )
        )
        if job_id is not None:
            statement = statement.where(Job.id == job_id)
        self.session.execute(statement)

    def _add_attempt(self, job: Job, user_id: int | None, llm: LLMChoice | None) -> None:
        self.session.add(
            JobAttempt(
                job_id=job.id,
                attempt=job.attempt,
                queued_at=job.queued_at,
                requested_by=user_id,
                llm_provider=llm.provider if llm else None,
                llm_model=llm.model if llm else None,
            )
        )
        self.session.flush()
