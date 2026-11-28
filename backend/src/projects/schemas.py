from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints

from src.accounts.constants import EMAIL_MAX_LENGTH
from src.accounts.models import User
from src.projects.constants import PROJECT_NAME_MAX_LENGTH, ProjectRole
from src.projects.models import Project, ProjectMember


class ProjectIn(BaseModel):
    # Not unique: two researchers can each have a "Pilot" project.
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=PROJECT_NAME_MAX_LENGTH),
    ]


class AddMemberIn(BaseModel):
    # Trimmed and lowercased by the service, the same way login compares emails.
    email: str = Field(max_length=EMAIL_MAX_LENGTH)
    role: ProjectRole = ProjectRole.MEMBER


class ProjectOut(BaseModel):
    id: int
    name: str
    created_at: datetime
    # None for an admin who is not a member of the project.
    my_role: ProjectRole | None

    @classmethod
    def from_project(cls, project: Project, my_role: ProjectRole | None) -> Self:
        return cls(id=project.id, name=project.name, created_at=project.created_at, my_role=my_role)


class MemberOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    role: ProjectRole
    is_active: bool
    added_at: datetime

    @classmethod
    def from_member(cls, member: ProjectMember, user: User) -> Self:
        return cls(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=ProjectRole(member.role),
            is_active=user.is_active,
            added_at=member.added_at,
        )
