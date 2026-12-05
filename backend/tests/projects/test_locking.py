"""Concurrency tests on two real connections, with committed data.

``db_session`` cannot be used here: its rows are never committed, so a second connection
would not see them. Each test commits its own rows and deletes them at the end.
"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.projects import service
from src.projects.constants import ProjectRole
from src.projects.dao import ProjectDAO
from src.projects.exceptions import ProjectOwnerRequiredError
from src.projects.models import Project, ProjectMember
from src.projects.types import ProjectAccess
from tests.auth_helpers import make_user
from tests.db import LOCK_WAIT_TIMEOUT_SECONDS, wait_until_a_connection_waits_for_a_lock
from tests.projects.helpers import add_to_project


@dataclass(frozen=True)
class TwoOwners:
    project_id: int
    first: User
    second: User


@pytest.fixture
def two_owners(migrated_engine: Engine, fast_password_hashing: None) -> Iterator[TwoOwners]:
    """A committed project with two owners; deleted, with its users, after the test."""
    with Session(migrated_engine, expire_on_commit=False) as session:
        first = make_user(session, email="lock-first@lab.example")
        second = make_user(session, email="lock-second@lab.example")
        project = service.create_project(session, first, "Lock test")
        add_to_project(session, project, second, ProjectRole.OWNER)
        session.commit()
    try:
        yield TwoOwners(project_id=project.id, first=first, second=second)
    finally:
        with Session(migrated_engine) as session:
            session.execute(delete(ProjectMember).where(ProjectMember.project_id == project.id))
            session.execute(delete(Project).where(Project.id == project.id))
            session.execute(delete(User).where(User.id.in_([first.id, second.id])))
            session.commit()


def owner_access(project_id: int, owner: User) -> ProjectAccess:
    return ProjectAccess(project_id=project_id, user=owner, role=ProjectRole.OWNER)


def remove_in_own_session(engine: Engine, access: ProjectAccess, user_id: int) -> None:
    with Session(engine) as session:
        service.remove_member(session, access, user_id)


def test_two_owners_removing_each_other_at_once_leave_one_owner(
    migrated_engine: Engine, two_owners: TwoOwners
) -> None:
    project_id = two_owners.project_id
    # The executor is exited last, so a failure closes the first session, releasing the
    # lock, before waiting for the second request's thread.
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        Session(migrated_engine, expire_on_commit=False) as first_request,
    ):
        # The first request holds the lock, as if it had just passed the owner check.
        ProjectDAO(first_request).get_for_update(project_id)
        second_request = executor.submit(
            remove_in_own_session,
            migrated_engine,
            owner_access(project_id, two_owners.second),
            two_owners.first.id,
        )
        wait_until_a_connection_waits_for_a_lock(migrated_engine)

        service.remove_member(
            first_request, owner_access(project_id, two_owners.first), two_owners.second.id
        )

        with pytest.raises(ProjectOwnerRequiredError):
            second_request.result(timeout=LOCK_WAIT_TIMEOUT_SECONDS)

    with Session(migrated_engine) as session:
        remaining = session.execute(
            select(ProjectMember.user_id, ProjectMember.role).where(
                ProjectMember.project_id == project_id
            )
        ).all()
    assert remaining == [(two_owners.first.id, ProjectRole.OWNER)]
