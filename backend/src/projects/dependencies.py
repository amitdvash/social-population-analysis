from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.dependencies import get_current_user
from src.accounts.models import User
from src.clients.postgres import get_db
from src.projects import service
from src.projects.constants import ProjectRole
from src.projects.exceptions import ProjectOwnerRequiredError
from src.projects.types import ProjectAccess


def get_project_member(
    project_id: Annotated[int, Path()],
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ProjectAccess:
    """Return the current user's access to the path's project, if they are a member or admin.

    Checked on every request, so a removed member loses access on their next one.
    """
    return service.get_access(db, user, project_id)


def require_project_owner(
    access: Annotated[ProjectAccess, Depends(get_project_member)],
) -> ProjectAccess:
    """Return the current user's access to the path's project, if they own it or are admin."""
    if access.role != ProjectRole.OWNER and access.user.role != Role.ADMIN:
        raise ProjectOwnerRequiredError()
    return access
