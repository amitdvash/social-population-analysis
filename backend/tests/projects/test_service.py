import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.models import User
from src.projects import service
from src.projects.constants import ProjectRole
from src.projects.dao import ProjectMemberDAO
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
from tests.auth_helpers import make_user
from tests.projects.helpers import add_to_project

# These tests hash passwords but do not use the app fixture, which turns fast hashing on.
pytestmark = pytest.mark.usefixtures("fast_password_hashing")

MISSING_PROJECT_ID = 999_999


@pytest.fixture
def owner(db_session: Session) -> User:
    return make_user(db_session, email="owner@lab.example")


@pytest.fixture
def project(db_session: Session, owner: User) -> Project:
    return service.create_project(db_session, owner, "Pilot")


def owner_access(project: Project, owner: User) -> ProjectAccess:
    return ProjectAccess(project_id=project.id, user=owner, role=ProjectRole.OWNER)


def member_ids(session: Session, project: Project) -> dict[int, ProjectRole]:
    return {
        user.id: ProjectRole(member.role)
        for member, user in ProjectMemberDAO(session).list_with_users(project.id)
    }


def test_create_project_makes_the_creator_its_only_owner(
    db_session: Session, owner: User, project: Project
) -> None:
    assert project.created_by == owner.id
    assert member_ids(db_session, project) == {owner.id: ProjectRole.OWNER}


def test_user_lists_only_their_projects_sorted_by_name_then_id(
    db_session: Session, owner: User
) -> None:
    other = make_user(db_session, email="other@lab.example")
    beta = service.create_project(db_session, owner, "Beta")
    alpha_first = service.create_project(db_session, owner, "Alpha")
    alpha_second = service.create_project(db_session, owner, "Alpha")
    service.create_project(db_session, other, "Aardvark")

    rows, total = service.list_projects(db_session, owner, page=1, page_size=20)

    assert [project.id for project, _ in rows] == [alpha_first.id, alpha_second.id, beta.id]
    assert all(role == ProjectRole.OWNER for _, role in rows)
    assert total == 3


def test_list_projects_returns_one_page_and_the_total(db_session: Session, owner: User) -> None:
    for name in ("A", "B", "C"):
        service.create_project(db_session, owner, name)

    rows, total = service.list_projects(db_session, owner, page=2, page_size=2)

    assert [project.name for project, _ in rows] == ["C"]
    assert total == 3


def test_admin_lists_every_project_with_their_role_or_none(
    db_session: Session, owner: User, project: Project
) -> None:
    admin = make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    admins_project = service.create_project(db_session, admin, "Admin's")

    rows, total = service.list_projects(db_session, admin, page=1, page_size=20)

    assert [(p.id, role) for p, role in rows] == [
        (admins_project.id, ProjectRole.OWNER),
        (project.id, None),
    ]
    assert total == 2


def test_member_gets_access_with_their_role(
    db_session: Session, owner: User, project: Project
) -> None:
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)

    access = service.get_access(db_session, member, project.id)

    assert access == ProjectAccess(project_id=project.id, user=member, role=ProjectRole.MEMBER)


@pytest.mark.parametrize("existing", [True, False])
def test_non_member_is_denied_whether_or_not_the_project_exists(
    db_session: Session, project: Project, existing: bool
) -> None:
    outsider = make_user(db_session, email="outsider@lab.example")

    with pytest.raises(ProjectAccessDeniedError):
        service.get_access(db_session, outsider, project.id if existing else MISSING_PROJECT_ID)


def test_admin_who_is_not_a_member_gets_access_without_a_role(
    db_session: Session, project: Project
) -> None:
    admin = make_user(db_session, email="admin@lab.example", role=Role.ADMIN)

    access = service.get_access(db_session, admin, project.id)

    assert access.role is None


def test_admin_who_is_a_member_gets_their_role(db_session: Session, project: Project) -> None:
    admin = make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    add_to_project(db_session, project, admin)

    assert service.get_access(db_session, admin, project.id).role == ProjectRole.MEMBER


def test_admin_gets_not_found_for_a_missing_project(db_session: Session) -> None:
    admin = make_user(db_session, email="admin@lab.example", role=Role.ADMIN)

    with pytest.raises(ProjectNotFoundError):
        service.get_access(db_session, admin, MISSING_PROJECT_ID)


def test_add_member_finds_the_user_by_trimmed_lowercase_email(
    db_session: Session, owner: User, project: Project
) -> None:
    colleague = make_user(db_session, email="colleague@lab.example")

    member, user = service.add_member(
        db_session, owner_access(project, owner), "  Colleague@LAB.example ", ProjectRole.MEMBER
    )

    assert user.id == colleague.id
    assert member.added_by == owner.id
    assert member_ids(db_session, project)[colleague.id] == ProjectRole.MEMBER


@pytest.mark.parametrize("email", ["nobody@lab.example", "deactivated@lab.example"])
def test_add_member_rejects_unknown_and_deactivated_emails_alike(
    db_session: Session, owner: User, project: Project, email: str
) -> None:
    make_user(db_session, email="deactivated@lab.example", is_active=False)

    with pytest.raises(UserNotFoundError) as error:
        service.add_member(db_session, owner_access(project, owner), email, ProjectRole.MEMBER)

    assert error.value.message == "No active user with this email."
    assert member_ids(db_session, project) == {owner.id: ProjectRole.OWNER}


def test_add_member_rejects_a_user_already_in_the_project(
    db_session: Session, owner: User, project: Project
) -> None:
    with pytest.raises(AlreadyMemberError):
        service.add_member(db_session, owner_access(project, owner), owner.email, ProjectRole.OWNER)


def test_a_caller_who_lost_ownership_before_the_lock_cannot_change_members(
    db_session: Session, owner: User, project: Project
) -> None:
    former_owner = make_user(db_session, email="former@lab.example")
    add_to_project(db_session, project, former_owner)
    # The dependency saw them as owner; another request demoted them before the lock.
    stale_access = owner_access(project, former_owner)

    make_user(db_session, email="colleague@lab.example")

    with pytest.raises(ProjectOwnerRequiredError):
        service.add_member(db_session, stale_access, "colleague@lab.example", ProjectRole.MEMBER)
    with pytest.raises(ProjectOwnerRequiredError):
        service.remove_member(db_session, stale_access, owner.id)

    assert set(member_ids(db_session, project)) == {owner.id, former_owner.id}


def test_remove_member_deletes_the_membership(
    db_session: Session, owner: User, project: Project
) -> None:
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)

    service.remove_member(db_session, owner_access(project, owner), member.id)

    assert member_ids(db_session, project) == {owner.id: ProjectRole.OWNER}


def test_remove_member_rejects_a_user_not_in_the_project(
    db_session: Session, owner: User, project: Project
) -> None:
    outsider = make_user(db_session, email="outsider@lab.example")

    with pytest.raises(MemberNotFoundError):
        service.remove_member(db_session, owner_access(project, owner), outsider.id)


def test_the_only_active_owner_cannot_be_removed(
    db_session: Session, owner: User, project: Project
) -> None:
    deactivated_owner = make_user(db_session, email="gone@lab.example", is_active=False)
    add_to_project(db_session, project, deactivated_owner, ProjectRole.OWNER)

    with pytest.raises(LastActiveOwnerError):
        service.remove_member(db_session, owner_access(project, owner), owner.id)

    assert owner.id in member_ids(db_session, project)


def test_an_owner_can_remove_another_owner_while_one_active_owner_remains(
    db_session: Session, owner: User, project: Project
) -> None:
    second_owner = make_user(db_session, email="second@lab.example")
    add_to_project(db_session, project, second_owner, ProjectRole.OWNER)

    service.remove_member(db_session, owner_access(project, owner), second_owner.id)

    assert member_ids(db_session, project) == {owner.id: ProjectRole.OWNER}


def test_handover_adds_the_new_owner_then_removes_the_old_one(
    db_session: Session, owner: User, project: Project
) -> None:
    successor = make_user(db_session, email="successor@lab.example")
    access = owner_access(project, owner)

    service.add_member(db_session, access, successor.email, ProjectRole.OWNER)
    service.remove_member(db_session, access, owner.id)

    assert member_ids(db_session, project) == {successor.id: ProjectRole.OWNER}


def test_members_can_be_removed_while_the_only_owner_is_deactivated(
    db_session: Session, owner: User, project: Project
) -> None:
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)
    owner.is_active = False
    admin = make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    admin_access = ProjectAccess(project_id=project.id, user=admin, role=None)

    service.remove_member(db_session, admin_access, member.id)

    assert member_ids(db_session, project) == {owner.id: ProjectRole.OWNER}


def test_a_deactivated_only_owner_is_removed_only_after_a_new_owner_is_added(
    db_session: Session, owner: User, project: Project
) -> None:
    owner.is_active = False
    admin = make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    successor = make_user(db_session, email="successor@lab.example")
    admin_access = ProjectAccess(project_id=project.id, user=admin, role=None)

    with pytest.raises(LastActiveOwnerError):
        service.remove_member(db_session, admin_access, owner.id)

    service.add_member(db_session, admin_access, successor.email, ProjectRole.OWNER)
    service.remove_member(db_session, admin_access, owner.id)

    assert member_ids(db_session, project) == {successor.id: ProjectRole.OWNER}


def test_remove_member_checks_the_role_in_the_database_not_a_stale_loaded_row(
    db_session: Session, owner: User, project: Project
) -> None:
    admin = make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    # Held, so the row stays in the session's identity map, which keeps only weak references.
    loaded_row = add_to_project(db_session, project, admin)
    # Another transaction makes the admin the only active owner after their row loaded.
    db_session.execute(
        update(ProjectMember)
        .where(ProjectMember.project_id == project.id, ProjectMember.user_id == admin.id)
        .values(role=ProjectRole.OWNER)
        .execution_options(synchronize_session=False)
    )
    owner.is_active = False
    admin_access = ProjectAccess(project_id=project.id, user=admin, role=ProjectRole.MEMBER)

    with pytest.raises(LastActiveOwnerError):
        service.remove_member(db_session, admin_access, admin.id)
    assert loaded_row.role == ProjectRole.OWNER
