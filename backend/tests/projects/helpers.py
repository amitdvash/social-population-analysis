"""Project setup helpers shared by the projects tests."""

from sqlalchemy.orm import Session

from src.accounts.models import User
from src.projects.constants import ProjectRole
from src.projects.dao import ProjectMemberDAO
from src.projects.models import Project, ProjectMember


def add_to_project(
    session: Session, project: Project, user: User, role: ProjectRole = ProjectRole.MEMBER
) -> ProjectMember:
    """Insert a membership row directly, without the owner check the service makes."""
    return ProjectMemberDAO(session).create(
        ProjectMember(project_id=project.id, user_id=user.id, role=role, added_by=user.id)
    )
