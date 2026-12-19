from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel

from src.accounts.models import User
from src.jobs.constants import JobStatus
from src.jobs.models import Job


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
    params: dict[str, Any]
    status: JobStatus
    progress: JobProgress
    error: JobError | None
    requested_by: JobRequester
    # Starts at 1 and goes up on every resume. `progress` carries over between attempts but
    # `started_at` does not, so a client needs it to tell whether the two belong together.
    attempt: int
    created_at: datetime
    # When the job last became queued: on creation and on every resume.
    queued_at: datetime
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
