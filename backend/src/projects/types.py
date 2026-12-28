from pydantic import BaseModel, ConfigDict

from src.accounts.constants import Role
from src.accounts.models import User
from src.projects.constants import ProjectRole


class ProjectAccess(BaseModel):
    """The current user's access to the project in the request path."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    project_id: int
    user: User
    # None for an admin who is not a member of the project.
    role: ProjectRole | None

    @property
    def is_owner_or_admin(self) -> bool:
        return self.role == ProjectRole.OWNER or self.user.role == Role.ADMIN
