"""The active-job limit under concurrent requests, on two real connections with committed data.

``db_session`` cannot be used here: its rows are never committed, so a second connection
would not see them. The fixture commits its rows and deletes them at the end.
"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, delete, func, select, text
from sqlalchemy.orm import Session

from src.accounts.dao import UserDAO
from src.accounts.models import User
from src.config import settings
from src.jobs import service
from src.jobs.exceptions import ActiveJobLimitError
from src.jobs.models import Job, JobAttempt
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project, ProjectMember
from src.projects.types import ProjectAccess
from tests.auth_helpers import make_user
from tests.db import LOCK_WAIT_TIMEOUT_SECONDS, wait_until_a_connection_waits_for_a_lock
from tests.jobs.helpers import PARAMS_JSON, TITLE


@pytest.fixture
def one_job_below_the_limit(
    migrated_engine: Engine, fast_password_hashing: None, monkeypatch: pytest.MonkeyPatch
) -> Iterator[ProjectAccess]:
    """A committed user with one active job and a limit of two; deleted after the test."""
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 2)
    with Session(migrated_engine, expire_on_commit=False) as session:
        user = make_user(session, email="limit-lock@lab.example")
        project = projects_service.create_project(session, user, "Limit lock test")
        access = ProjectAccess(project_id=project.id, user=user, role=ProjectRole.OWNER)
        service.create_job(session, access, "record", PARAMS_JSON, title=TITLE)
    try:
        yield access
    finally:
        with Session(migrated_engine) as session:
            job_ids = select(Job.id).where(Job.project_id == project.id)
            session.execute(delete(JobAttempt).where(JobAttempt.job_id.in_(job_ids)))
            session.execute(delete(Job).where(Job.project_id == project.id))
            session.execute(delete(ProjectMember).where(ProjectMember.project_id == project.id))
            session.execute(delete(Project).where(Project.id == project.id))
            session.execute(delete(User).where(User.id == user.id))
            session.commit()


def create_in_own_session(engine: Engine, access: ProjectAccess) -> None:
    with Session(engine) as session:
        service.create_job(session, access, "record", PARAMS_JSON, title=TITLE)


def test_two_requests_at_once_cannot_both_pass_the_limit(
    migrated_engine: Engine, one_job_below_the_limit: ProjectAccess
) -> None:
    access = one_job_below_the_limit
    # The executor is exited last, so a failure closes the first session, releasing the
    # lock, before waiting for the second request's thread.
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        Session(migrated_engine, expire_on_commit=False) as first_request,
    ):
        # The first request holds the lock, as if it had just taken it in create_job.
        UserDAO(first_request).get_for_update(access.user.id)
        second_request = executor.submit(create_in_own_session, migrated_engine, access)
        wait_until_a_connection_waits_for_a_lock(migrated_engine)

        service.create_job(first_request, access, "record", PARAMS_JSON, title=TITLE)

        with pytest.raises(ActiveJobLimitError):
            second_request.result(timeout=LOCK_WAIT_TIMEOUT_SECONDS)

    with Session(migrated_engine) as session:
        active = session.scalar(
            select(func.count()).select_from(Job).where(Job.requested_by == access.user.id)
        )
    assert active == 2


def test_the_user_lock_does_not_block_inserts_that_reference_the_user(
    migrated_engine: Engine, one_job_below_the_limit: ProjectAccess
) -> None:
    access = one_job_below_the_limit
    with (
        Session(migrated_engine) as first_request,
        Session(migrated_engine) as second_request,
    ):
        UserDAO(first_request).get_for_update(access.user.id)
        # Fails with LockNotAvailable instead of waiting, if the insert's foreign-key
        # check on the user row conflicts with the lock.
        second_request.execute(text("SET LOCAL lock_timeout = '2s'"))

        # A project row and a membership row, both with a foreign key to the user.
        project = projects_service.create_project(second_request, access.user, "While locked")
        second_request.execute(delete(ProjectMember).where(ProjectMember.project_id == project.id))
        second_request.execute(delete(Project).where(Project.id == project.id))
        second_request.commit()
