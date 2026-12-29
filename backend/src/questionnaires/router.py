from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.accounts import service as accounts_service
from src.accounts.dependencies import get_current_user
from src.accounts.models import User
from src.clients.postgres import get_db
from src.features.dependencies import require_feature
from src.jobs.schemas import JobOut
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess
from src.questionnaires import service
from src.questionnaires.schemas import (
    AddModelIn,
    AuthorScoresOut,
    ModelListOut,
    ModelOut,
    QuestionnaireOut,
    QuestionnaireRunParams,
    RunLimitsOut,
    RunSummaryOut,
)
from src.shared.export import ExportFormat
from src.shared.schemas import Page, PageParams

FEATURE = "questionnaires"

router = APIRouter(
    prefix="/api/questionnaires",
    tags=["questionnaires"],
    dependencies=[Depends(get_current_user), Depends(require_feature(FEATURE))],
)
runs_router = APIRouter(
    prefix="/api/projects/{project_id}/questionnaire-runs",
    tags=["questionnaires"],
    dependencies=[Depends(require_feature(FEATURE))],
)

CurrentUser = Annotated[User, Depends(get_current_user)]
DB = Annotated[Session, Depends(get_db)]
MemberAccess = Annotated[ProjectAccess, Depends(get_project_member)]


@router.get("")
def list_questionnaires() -> list[QuestionnaireOut]:
    return [QuestionnaireOut.model_validate(item) for item in service.list_questionnaires()]


@router.get("/models")
def list_models(user: CurrentUser, db: DB) -> list[ModelOut]:
    return service.list_models(db, user)


@router.get("/addable-models")
def list_addable_models(user: CurrentUser, db: DB) -> list[ModelListOut]:
    return [ModelListOut.model_validate(item) for item in service.list_addable_models(db, user)]


# The model is in the body or the query, never in the path: its name may have "/" and ":".
@router.post("/added-models", status_code=status.HTTP_204_NO_CONTENT)
def add_model(body: AddModelIn, user: CurrentUser, db: DB) -> None:
    service.add_model(db, user, body.provider, body.model)


@router.delete("/added-models", status_code=status.HTTP_204_NO_CONTENT)
def remove_model(provider: str, model: str, user: CurrentUser, db: DB) -> None:
    accounts_service.remove_llm_model(db, user, provider, model)


@router.get("/run-limits")
def get_run_limits() -> RunLimitsOut:
    return RunLimitsOut(can_add_models=service.can_add_models())


@runs_router.post("", status_code=status.HTTP_201_CREATED)
def start_questionnaire_run(params: QuestionnaireRunParams, access: MemberAccess, db: DB) -> JobOut:
    return JobOut.from_job(service.start_run(db, access, params), access.user)


@runs_router.get("")
def list_questionnaire_runs(
    params: Annotated[PageParams, Query()], access: MemberAccess, db: DB
) -> Page[JobOut]:
    rows, total = service.list_runs(db, access.project_id, params.page, params.page_size)
    return Page(
        items=[JobOut.from_job(job, requester) for job, requester in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@runs_router.get("/{job_id}/summary")
def get_questionnaire_run_summary(job_id: int, access: MemberAccess, db: DB) -> RunSummaryOut:
    return service.summarize_run(db, access.project_id, job_id)


@runs_router.get("/{job_id}/authors")
def list_questionnaire_run_authors(
    job_id: int, params: Annotated[PageParams, Query()], access: MemberAccess, db: DB
) -> Page[AuthorScoresOut]:
    authors, total = service.list_author_scores(
        db, access.project_id, job_id, params.page, params.page_size
    )
    return Page(items=authors, total=total, page=params.page, page_size=params.page_size)


@runs_router.get(
    "/{job_id}/scores",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "One row per author: population, outcome and a score per trait",
            "content": {
                ExportFormat.CSV.media_type: {"schema": {"type": "string"}},
                ExportFormat.XLSX.media_type: {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
def download_questionnaire_run_scores(
    job_id: int,
    export_format: Annotated[ExportFormat, Query(alias="format")],
    access: MemberAccess,
    db: DB,
) -> StreamingResponse:
    filename, content = service.export_scores(db, access.project_id, job_id, export_format)
    return StreamingResponse(
        content,
        media_type=export_format.media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
