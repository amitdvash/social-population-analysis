from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.jobs import runner, service
from src.jobs.constants import JobStatus
from src.jobs.schemas import (
    JobDetailOut,
    JobListItemOut,
    JobOut,
    ResumeJobIn,
    ResumeOptionOut,
)
from src.jobs.types import LLMChoice
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess
from src.shared.export import ExportFormat
from src.shared.responses import download_responses, file_response
from src.shared.schemas import Page, PageParams

router = APIRouter(prefix="/api/projects/{project_id}/jobs", tags=["jobs"])


@router.get("")
def list_jobs(
    params: Annotated[PageParams, Query()],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
    status: Annotated[list[JobStatus] | None, Query()] = None,
) -> Page[JobListItemOut]:
    rows, total = service.list_jobs(db, access.project_id, status, params.page, params.page_size)
    return Page(
        items=[
            JobListItemOut.from_job_and_selection(job, requester, service.recorded_selection(job))
            for job, requester in rows
        ],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{job_id}")
def get_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobDetailOut:
    job, requester = service.get_job(db, access.project_id, job_id)
    return JobDetailOut.from_job_and_attempts(
        job,
        requester,
        service.list_attempts(db, job.id),
        can_delete=service.can_delete_job(access, job),
        own_parameters=service.describe_own_params(job),
    )


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    service.delete_job(db, access, job_id)


@router.get(
    "/{job_id}/results",
    response_class=StreamingResponse,
    responses=download_responses("The run's stored rows, with each author's population"),
)
def download_results(
    job_id: int,
    export_format: Annotated[ExportFormat, Query(alias="format")],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    filename, content = service.export_results(db, access.project_id, job_id, export_format)
    return file_response(filename, content, export_format)


@router.get("/{job_id}/resume-options")
def list_resume_options(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ResumeOptionOut]:
    options = service.list_resume_options(db, access, job_id)
    return [ResumeOptionOut.model_validate(option) for option in options]


@router.post("/{job_id}/resume")
def resume_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
    choice: ResumeJobIn | None = None,
) -> JobOut:
    llm = None if choice is None else LLMChoice(**choice.model_dump())
    job, requester = runner.resume(db, access, job_id, llm)
    return JobOut.from_job(job, requester)


@router.post("/{job_id}/cancel")
def cancel_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job, requester = service.cancel_job(db, access, job_id)
    return JobOut.from_job(job, requester)


@router.post("/{job_id}/stop")
def stop_job(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job, requester = service.stop_job(db, access, job_id)
    return JobOut.from_job(job, requester)
