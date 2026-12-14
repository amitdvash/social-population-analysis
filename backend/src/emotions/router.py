from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.emotions import service
from src.emotions.schemas import EmotionsRunParams
from src.jobs.schemas import JobOut
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess

router = APIRouter(prefix="/api/projects/{project_id}/emotions", tags=["emotions"])


@router.post("/runs", status_code=status.HTTP_201_CREATED)
def start_run(
    params: EmotionsRunParams,
    access: Annotated[ProjectAccess, Depends(get_project_member)],
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job = service.start_run(db, access, params)
    return JobOut.from_job(job, access.user)
