from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.accounts.dependencies import get_current_user
from src.accounts.models import User
from src.clients.postgres import get_db
from src.projects import service
from src.projects.constants import ProjectRole
from src.projects.dependencies import get_project_member, require_project_owner
from src.projects.schemas import AddMemberIn, MemberOut, ProjectIn, ProjectOut
from src.projects.types import ProjectAccess
from src.shared.schemas import Page, PageParams

router = APIRouter(prefix="/api/projects", tags=["projects"])

CurrentUser = Annotated[User, Depends(get_current_user)]
DB = Annotated[Session, Depends(get_db)]
MemberAccess = Annotated[ProjectAccess, Depends(get_project_member)]
OwnerAccess = Annotated[ProjectAccess, Depends(require_project_owner)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectIn, user: CurrentUser, db: DB) -> ProjectOut:
    project = service.create_project(db, user, body.name)
    return ProjectOut.from_project(project, ProjectRole.OWNER)


@router.get("")
def list_projects(
    params: Annotated[PageParams, Query()], user: CurrentUser, db: DB
) -> Page[ProjectOut]:
    rows, total = service.list_projects(db, user, params.page, params.page_size)
    return Page(
        items=[ProjectOut.from_project(project, role) for project, role in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{project_id}")
def get_project(access: MemberAccess, db: DB) -> ProjectOut:
    project = service.get_project(db, access.project_id)
    return ProjectOut.from_project(project, access.role)


@router.get("/{project_id}/members")
def list_members(access: MemberAccess, db: DB) -> list[MemberOut]:
    rows = service.list_members(db, access.project_id)
    return [MemberOut.from_member(member, user) for member, user in rows]


@router.post("/{project_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(body: AddMemberIn, access: OwnerAccess, db: DB) -> MemberOut:
    member, user = service.add_member(db, access, body.email, body.role)
    return MemberOut.from_member(member, user)


@router.delete("/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(user_id: int, access: OwnerAccess, db: DB) -> None:
    service.remove_member(db, access, user_id)
