from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.jobs import runner, service
from src.jobs.schemas import JobOut
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess

router = APIRouter(prefix="/api/projects/{project_id}/jobs", tags=["jobs"])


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
