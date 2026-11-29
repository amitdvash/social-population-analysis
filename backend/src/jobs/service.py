import logging
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.jobs.constants import JobStatus
from src.jobs.dao import JobDAO
from src.jobs.exceptions import JobNotFoundError
from src.jobs.models import Job
from src.projects.types import ProjectAccess

logger = logging.getLogger(__name__)


def create_job(
    session: Session, access: ProjectAccess, job_type: str, params: dict[str, Any]
) -> Job:
    """Record a new job as queued, at attempt 1, and commit."""
    job = JobDAO(session).create(
        Job(
            project_id=access.project_id,
            requested_by=access.user.id,
            type=job_type,
            params=params,
            status=JobStatus.QUEUED,
        )
    )
    session.commit()
    return job


def get_job(session: Session, project_id: int, job_id: int) -> tuple[Job, User]:
    """Return the job and the user who requested it.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
    """
    row = JobDAO(session).get_in_project(project_id, job_id)
    if row is None:
        raise JobNotFoundError()
    return row


def mark_running(session: Session, job_id: int, attempt: int) -> Job | None:
    """Move a queued job to running and return it; None if it was not queued at this attempt.

    None is what a duplicate delivery from Redis gets, since the first copy already moved
    the job on.
    """
    started = JobDAO(session).update_if(
        job_id, attempt, JobStatus.QUEUED, {"status": JobStatus.RUNNING, "started_at": func.now()}
    )
    session.commit()
    if not started:
        return None
    job = JobDAO(session).get(job_id)
    if job is not None:
        logger.info(
            "Job %s started: project %s, type %s, attempt %s",
            job.id,
            job.project_id,
            job.type,
            attempt,
        )
    return job


def mark_succeeded(session: Session, job_id: int, attempt: int) -> None:
    """Move a running job to succeeded, if it is still running at this attempt."""
    succeeded = JobDAO(session).update_if(
        job_id,
        attempt,
        JobStatus.RUNNING,
        {"status": JobStatus.SUCCEEDED, "finished_at": func.now()},
    )
    session.commit()
    if succeeded:
        logger.info("Job %s succeeded, attempt %s", job_id, attempt)


def mark_failed(
    session: Session,
    job_id: int,
    attempt: int,
    from_status: JobStatus,
    error_code: str,
    error_message: str,
) -> None:
    """Move a job to failed with an error safe to show users, if it is still at from_status."""
    failed = JobDAO(session).update_if(
        job_id,
        attempt,
        from_status,
        {
            "status": JobStatus.FAILED,
            "error_code": error_code,
            "error_message": error_message,
            "finished_at": func.now(),
        },
    )
    session.commit()
    if failed:
        logger.info("Job %s failed with %s, attempt %s", job_id, error_code, attempt)


def record_progress(
    session: Session, job_id: int, attempt: int, done: int, total: int | None
) -> None:
    """Store the job's progress, in its own short transaction, if it is still running."""
    JobDAO(session).update_if(
        job_id, attempt, JobStatus.RUNNING, {"progress_done": done, "progress_total": total}
    )
    session.commit()
