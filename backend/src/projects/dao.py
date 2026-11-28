from collections.abc import Sequence

from sqlalchemy import func, select

from src.accounts.models import User
from src.projects.constants import ProjectRole
from src.projects.models import Project, ProjectMember
from src.shared.dao import BaseDAO

# Names are not unique, so the id keeps the order stable across pages.
PROJECT_ORDER = (Project.name, Project.id)


class ProjectDAO(BaseDAO[Project]):
    model = Project

    def get_for_update(self, project_id: int) -> Project | None:
        """Return the project and lock its row until the transaction ends."""
        return self.session.scalar(
            select(Project).where(Project.id == project_id).with_for_update()
        )

    def list_page_all(self, page: int, page_size: int) -> tuple[list[Project], int]:
        """Return one page of every project, and the total number of projects."""
        return self.list_page(page, page_size, order_by=PROJECT_ORDER)

    def list_page_for_user(
        self, user_id: int, page: int, page_size: int
    ) -> tuple[list[Project], int]:
        """Return one page of the projects this user is a member of, and their total."""
        statement = (
            select(Project)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user_id)
            .order_by(*PROJECT_ORDER)
        )
        return self.paginate(statement, page, page_size)


class ProjectMemberDAO(BaseDAO[ProjectMember]):
    model = ProjectMember

    def get_member(self, project_id: int, user_id: int) -> ProjectMember | None:
        """Return the membership row as the database has it now, even if already loaded.

        ``get`` answers from the session's identity map, and a plain select reuses the
        loaded object's old values; another transaction may have deleted or replaced the
        row since.
        """
        return self.session.scalar(
            select(ProjectMember)
            .where(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
            .execution_options(populate_existing=True)
        )

    def roles_for(self, user_id: int, project_ids: Sequence[int]) -> dict[int, ProjectRole]:
        """Return this user's role in each of these projects they are a member of."""
        rows = self.session.execute(
            select(ProjectMember.project_id, ProjectMember.role).where(
                ProjectMember.user_id == user_id, ProjectMember.project_id.in_(project_ids)
            )
        )
        return {project_id: ProjectRole(role) for project_id, role in rows}

    def list_with_users(self, project_id: int) -> list[tuple[ProjectMember, User]]:
        """Return the project's members with their user rows, in the order they were added."""
        rows = self.session.execute(
            select(ProjectMember, User)
            .join(User, User.id == ProjectMember.user_id)
            .where(ProjectMember.project_id == project_id)
            .order_by(ProjectMember.added_at, ProjectMember.user_id)
        )
        return [(member, user) for member, user in rows]

    def count_active_owners_excluding(self, project_id: int, user_id: int) -> int:
        """Count the project's owners with active accounts, other than this user."""
        count = self.session.scalar(
            select(func.count())
            .select_from(ProjectMember)
            .join(User, User.id == ProjectMember.user_id)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.role == ProjectRole.OWNER,
                ProjectMember.user_id != user_id,
                User.is_active,
            )
        )
        return count or 0

    def delete(self, member: ProjectMember) -> None:
        """Delete the membership row and flush."""
        self.session.delete(member)
        self.session.flush()
