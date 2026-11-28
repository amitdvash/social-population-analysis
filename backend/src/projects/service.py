import logging

from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.dao import UserDAO
from src.accounts.models import User
from src.accounts.service import normalize_email
from src.projects.constants import ProjectRole
from src.projects.dao import ProjectDAO, ProjectMemberDAO
from src.projects.exceptions import (
    AlreadyMemberError,
    LastActiveOwnerError,
    MemberNotFoundError,
    ProjectAccessDeniedError,
    ProjectNotFoundError,
    ProjectOwnerRequiredError,
    UserNotFoundError,
)
from src.projects.models import Project, ProjectMember
from src.projects.types import ProjectAccess

logger = logging.getLogger(__name__)


def create_project(session: Session, user: User, name: str) -> Project:
    """Create a project with this user as its only owner."""
    project = ProjectDAO(session).create(Project(name=name, created_by=user.id))
    ProjectMemberDAO(session).create(
        ProjectMember(
            project_id=project.id, user_id=user.id, role=ProjectRole.OWNER, added_by=user.id
        )
    )
    session.commit()
    logger.info("Project %s created by user %s", project.id, user.id)
    return project


def list_projects(
    session: Session, user: User, page: int, page_size: int
) -> tuple[list[tuple[Project, ProjectRole | None]], int]:
    """Return one page of the projects the user may see with their role in each, and the total.

    An admin sees every project; anyone else sees the projects they are a member of.
    """
    dao = ProjectDAO(session)
    if user.role == Role.ADMIN:
        projects, total = dao.list_page_all(page, page_size)
    else:
        projects, total = dao.list_page_for_user(user.id, page, page_size)
    roles = ProjectMemberDAO(session).roles_for(user.id, [project.id for project in projects])
    return [(project, roles.get(project.id)) for project in projects], total


def get_access(session: Session, user: User, project_id: int) -> ProjectAccess:
    """Return the user's access to the project.

    Raises:
        ProjectAccessDeniedError: a non-admin is not a member, whether or not the project
            exists, so the response does not reveal which ids exist.
        ProjectNotFoundError: an admin asked for a project that does not exist.
    """
    member = ProjectMemberDAO(session).get((project_id, user.id))
    if member is not None:
        return ProjectAccess(project_id=project_id, user=user, role=ProjectRole(member.role))
    if user.role != Role.ADMIN:
        raise ProjectAccessDeniedError()
    if ProjectDAO(session).get(project_id) is None:
        raise ProjectNotFoundError()
    return ProjectAccess(project_id=project_id, user=user, role=None)


def get_project(session: Session, project_id: int) -> Project:
    """Return the project, or raise ``ProjectNotFoundError``."""
    project = ProjectDAO(session).get(project_id)
    if project is None:
        raise ProjectNotFoundError()
    return project


def list_members(session: Session, project_id: int) -> list[tuple[ProjectMember, User]]:
    """Return the project's members with their user rows."""
    return ProjectMemberDAO(session).list_with_users(project_id)


def add_member(
    session: Session, access: ProjectAccess, email: str, role: ProjectRole
) -> tuple[ProjectMember, User]:
    """Add the active user with this email to the project.

    The project row stays locked until the commit, so two requests adding the same user
    run one after the other and the second sees the first's row.

    Raises:
        UserNotFoundError: no account with this email, or it is deactivated; one error, so
            deactivation is not revealed.
        ProjectOwnerRequiredError: the caller stopped being an owner while waiting for the lock.
        AlreadyMemberError: the user is already in the project.
    """
    user = UserDAO(session).get_by_email(normalize_email(email))
    if user is None or not user.is_active:
        raise UserNotFoundError()
    lock_project_as_owner(session, access)
    members = ProjectMemberDAO(session)
    if members.get_member(access.project_id, user.id) is not None:
        raise AlreadyMemberError()
    member = members.create(
        ProjectMember(
            project_id=access.project_id, user_id=user.id, role=role, added_by=access.user.id
        )
    )
    session.commit()
    logger.info(
        "User %s added user %s to project %s as %s",
        access.user.id,
        user.id,
        access.project_id,
        role,
    )
    return member, user


def remove_member(session: Session, access: ProjectAccess, user_id: int) -> None:
    """Remove the user from the project; their datasets and jobs stay in it.

    The project row stays locked until the commit, so two owners removing each other at
    the same time cannot both pass the owner check and leave the project with none.

    Raises:
        ProjectOwnerRequiredError: the caller stopped being an owner while waiting for the lock.
        MemberNotFoundError: the user is not in the project.
        LastActiveOwnerError: the user is an owner and no other owner with an active
            account would remain.
    """
    lock_project_as_owner(session, access)
    members = ProjectMemberDAO(session)
    member = members.get_member(access.project_id, user_id)
    if member is None:
        raise MemberNotFoundError()
    if (
        member.role == ProjectRole.OWNER
        and members.count_active_owners_excluding(access.project_id, user_id) == 0
    ):
        raise LastActiveOwnerError()
    members.delete(member)
    session.commit()
    logger.info(
        "User %s removed user %s from project %s", access.user.id, user_id, access.project_id
    )


def lock_project_as_owner(session: Session, access: ProjectAccess) -> None:
    """Lock the project row, then check that the caller is still an owner or an admin.

    The dependency checked ownership before the lock; a request that held the lock may
    have removed the caller since.
    """
    ProjectDAO(session).get_for_update(access.project_id)
    if access.user.role == Role.ADMIN:
        return
    caller = ProjectMemberDAO(session).get_member(access.project_id, access.user.id)
    if caller is None or caller.role != ProjectRole.OWNER:
        raise ProjectOwnerRequiredError()
