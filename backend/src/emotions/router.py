from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.emotions import service
from src.emotions.schemas import AuthorScoresPage, EmotionsRunParams, PopulationScoresList
from src.jobs.schemas import JobOut
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess
from src.shared.export import ExportFormat, download_responses
from src.shared.schemas import PageParams

router = APIRouter(prefix="/api/projects/{project_id}/emotions", tags=["emotions"])


@router.post("/runs", status_code=status.HTTP_201_CREATED)
def start_run(
    params: EmotionsRunParams,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job = service.start_run(db, access, params)
    return JobOut.from_job(job, access.user)


@router.get("/runs/{job_id}/authors")
def read_author_scores(
    job_id: int,
    params: Annotated[PageParams, Query()],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthorScoresPage:
    return service.read_author_scores(db, access.project_id, job_id, params.page, params.page_size)


@router.get("/runs/{job_id}/populations")
def read_population_scores(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> PopulationScoresList:
    return service.read_population_scores(db, access.project_id, job_id)


@router.get(
    "/runs/{job_id}/authors/download",
    response_class=StreamingResponse,
    responses=download_responses("Every author's mean scores, as GET authors gives them"),
)
def download_author_scores(
    job_id: int,
    export_format: Annotated[ExportFormat, Query(alias="format")],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    filename, content = service.export_author_scores(db, access.project_id, job_id, export_format)
    return _file_response(filename, content, export_format)


@router.get(
    "/runs/{job_id}/populations/download",
    response_class=StreamingResponse,
    responses=download_responses("Every population's mean scores, as GET populations gives them"),
)
def download_population_scores(
    job_id: int,
    export_format: Annotated[ExportFormat, Query(alias="format")],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    filename, content = service.export_population_scores(
        db, access.project_id, job_id, export_format
    )
    return _file_response(filename, content, export_format)


def _file_response(
    filename: str, content: Iterator[bytes], export_format: ExportFormat
) -> StreamingResponse:
    return StreamingResponse(
        content,
        media_type=export_format.media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
