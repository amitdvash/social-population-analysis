from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, UploadFile, status
from pydantic import Json
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.datasets import service
from src.datasets.schemas import (
    DatasetName,
    DatasetOut,
    DatasetStatsOut,
    PostScopeOut,
    SelectionIn,
)
from src.datasets.types import ColumnMapping
from src.projects.dependencies import get_project_member
from src.projects.types import ProjectAccess
from src.shared.schemas import Page, PageParams
from src.shared.types import SelectionCount

router = APIRouter(prefix="/api/projects/{project_id}/datasets", tags=["datasets"])

DB = Annotated[Session, Depends(get_db)]
MemberAccess = Annotated[ProjectAccess, Depends(get_project_member)]


@router.post("", status_code=status.HTTP_201_CREATED)
def upload_dataset(
    name: Annotated[DatasetName, Form()],
    authors_file: UploadFile,
    posts_file: UploadFile,
    # One JSON form field, since a multipart request cannot carry a nested JSON body next
    # to files; a bad shape is a normal 422 that names the field.
    mapping: Annotated[Json[ColumnMapping], Form()],
    access: MemberAccess,
    db: DB,
) -> DatasetOut:
    dataset, uploader = service.upload_dataset(
        db, access, name, authors_file.file, posts_file.file, mapping
    )
    return DatasetOut.from_dataset(dataset, uploader)


@router.get("")
def list_datasets(
    params: Annotated[PageParams, Query()], access: MemberAccess, db: DB
) -> Page[DatasetOut]:
    rows, total = service.list_datasets(db, access.project_id, params.page, params.page_size)
    return Page(
        items=[DatasetOut.from_dataset(dataset, uploader) for dataset, uploader in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{dataset_id}/stats")
def dataset_stats(dataset_id: int, access: MemberAccess, db: DB) -> DatasetStatsOut:
    return service.dataset_stats(db, access.project_id, dataset_id)


@router.post("/{dataset_id}/selection-count")
def count_selection(
    dataset_id: int, selection: SelectionIn, access: MemberAccess, db: DB
) -> SelectionCount:
    return service.count_selection(
        db, access.project_id, dataset_id, selection.post_filters or [], selection.populations
    )


@router.get("/{dataset_id}/post-scope")
def post_scope(dataset_id: int, access: MemberAccess, db: DB) -> PostScopeOut:
    return service.post_scope(db, access.project_id, dataset_id)
