from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.emotions import service
from src.emotions.schemas import (
    AuthorScoresPage,
    EmotionsRunParams,
    PeriodParams,
    PopulationScoresList,
    PopulationScoresOverTime,
    PostDays,
    Weighting,
)
from src.features.dependencies import require_feature
from src.jobs.schemas import JobOut
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess
from src.shared.export import ExportFormat
from src.shared.responses import download_responses, file_response
from src.shared.schemas import PageParams

router = APIRouter(
    prefix="/api/projects/{project_id}/emotions",
    tags=["emotions"],
    dependencies=[Depends(require_feature("emotions"))],
)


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
    weighting: Weighting = Weighting.AUTHOR,
) -> PopulationScoresList:
    return service.read_population_scores(db, access.project_id, job_id, weighting)


@router.get("/runs/{job_id}/post-days")
def read_post_days(
    job_id: int,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> PostDays:
    return service.read_post_days(db, access.project_id, job_id)


@router.get("/runs/{job_id}/populations/over-time")
def read_population_scores_over_time(
    job_id: int,
    period: Annotated[PeriodParams, Query()],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
    weighting: Weighting = Weighting.AUTHOR,
) -> PopulationScoresOverTime:
    return service.read_population_scores_over_time(
        db, access.project_id, job_id, period, weighting
    )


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
    return file_response(filename, content, export_format)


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
    weighting: Weighting = Weighting.AUTHOR,
) -> StreamingResponse:
    filename, content = service.export_population_scores(
        db, access.project_id, job_id, export_format, weighting
    )
    return file_response(filename, content, export_format)


@router.get(
    "/runs/{job_id}/populations/over-time/download",
    response_class=StreamingResponse,
    responses=download_responses(
        "Every population's mean scores in each period, as GET populations/over-time gives them"
    ),
)
def download_population_scores_over_time(
    job_id: int,
    period: Annotated[PeriodParams, Query()],
    export_format: Annotated[ExportFormat, Query(alias="format")],
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
    weighting: Weighting = Weighting.AUTHOR,
) -> StreamingResponse:
    filename, content = service.export_population_scores_over_time(
        db, access.project_id, job_id, period, export_format, weighting
    )
    return file_response(filename, content, export_format)
