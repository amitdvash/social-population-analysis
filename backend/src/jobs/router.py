from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.jobs import runner, service
from src.jobs.constants import JobStatus
from src.jobs.schemas import JobOut
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess
from src.shared.schemas import Page, PageParams

router = APIRouter(prefix="/api/projects/{project_id}/jobs", tags=["jobs"])


@router.get("")
def list_jobs(
    params: Annotated[PageParams, Query()],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
    status: Annotated[list[JobStatus] | None, Query()] = None,
) -> Page[JobOut]:
    rows, total = service.list_jobs(db, access.project_id, status, params.page, params.page_size)
    return Page(
        items=[JobOut.from_job(job, requester) for job, requester in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{job_id}")
def get_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job, requester = service.get_job(db, access.project_id, job_id)
    return JobOut.from_job(job, requester)


@router.post("/{job_id}/resume")
def resume_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job, requester = runner.resume(db, access, job_id)
    return JobOut.from_job(job, requester)


@router.post("/{job_id}/cancel")
def cancel_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job, requester = service.cancel_job(db, access.project_id, job_id)
    return JobOut.from_job(job, requester)
