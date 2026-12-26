"""Two identical emotions runs requested at once, on two real connections with committed data.

``db_session`` cannot be used here: its rows are never committed, so a second connection
would not see them. The fixture commits its rows and deletes them at the end.
"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.datasets.models import Dataset
from src.emotions import service
from src.emotions.exceptions import SameRunActiveError
from src.emotions.schemas import EmotionsRunParams
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.models import Job, JobAttempt
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project, ProjectMember
from src.projects.types import ProjectAccess
from tests.auth_helpers import make_user
from tests.db import LOCK_WAIT_TIMEOUT_SECONDS, wait_until_a_connection_waits_for_a_lock

pytestmark = pytest.mark.usefixtures("redis_server")


@pytest.fixture
def two_members(
    migrated_engine: Engine, fast_password_hashing: None
) -> Iterator[tuple[ProjectAccess, ProjectAccess, int]]:
    """Two users of one project and its dataset, committed; deleted after the test.

    Two users, so the lock create_job takes on the requester's row does not serialize them.
    """
    with Session(migrated_engine, expire_on_commit=False) as session:
        first = make_user(session, email="same-run-1@lab.example")
        second = make_user(session, email="same-run-2@lab.example")
        project = projects_service.create_project(session, first, "Same run lock test")
        dataset = Dataset(
            project_id=project.id,
            uploaded_by=first.id,
            name="Locked",
            storage_dir="datasets/locked",
            authors_read=1,
            authors_kept=1,
            posts_read=1,
            posts_kept=1,
            rejected_authors={},
            rejected_posts={},
            population_counts=None,
            authors_without_population=None,
            column_mapping={},
        )
        session.add(dataset)
        session.commit()
    try:
        yield (
            ProjectAccess(project_id=project.id, user=first, role=ProjectRole.OWNER),
            ProjectAccess(project_id=project.id, user=second, role=ProjectRole.OWNER),
            dataset.id,
        )
    finally:
        with Session(migrated_engine) as session:
            job_ids = select(Job.id).where(Job.project_id == project.id)
            session.execute(delete(JobAttempt).where(JobAttempt.job_id.in_(job_ids)))
            session.execute(delete(Job).where(Job.project_id == project.id))
            session.execute(delete(Dataset).where(Dataset.project_id == project.id))
            session.execute(delete(ProjectMember).where(ProjectMember.project_id == project.id))
            session.execute(delete(Project).where(Project.id == project.id))
            session.execute(delete(User).where(User.id.in_([first.id, second.id])))
            session.commit()


def start_in_own_session(engine: Engine, access: ProjectAccess, dataset_id: int) -> None:
    with Session(engine) as session:
        service.start_run(session, access, EmotionsRunParams(dataset_id=dataset_id))


def test_two_identical_requests_at_once_queue_one_run(
    migrated_engine: Engine,
    two_members: tuple[ProjectAccess, ProjectAccess, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second, dataset_id = two_members
    # The feature row of emotions_on is in db_session's open transaction, which these
    # sessions cannot see; committing one here would wait on its lock. The gate is
    # tested in test_feature.py.
    monkeypatch.setattr(jobs_service.feature_status, "require_job_type_usable", lambda *_: None)
    enqueue = runner.enqueue
    # The executor is exited last, so a failure closes the first session, releasing the
    # lock, before waiting for the second request's thread.
    with ThreadPoolExecutor(max_workers=1) as executor:
        second_request = None

        def enqueue_once_the_second_request_waits(*args: Any, **kwargs: Any) -> Job:
            # The first request has checked for an identical run and is about to insert its
            # own: the moment a second request without the lock would get through.
            nonlocal second_request
            if second_request is None:
                second_request = executor.submit(
                    start_in_own_session, migrated_engine, second, dataset_id
                )
                wait_until_a_connection_waits_for_a_lock(migrated_engine)
            return enqueue(*args, **kwargs)

        monkeypatch.setattr(service.runner, "enqueue", enqueue_once_the_second_request_waits)
        with Session(migrated_engine) as first_request:
            service.start_run(first_request, first, EmotionsRunParams(dataset_id=dataset_id))

        assert second_request is not None
        with pytest.raises(SameRunActiveError):
            second_request.result(timeout=LOCK_WAIT_TIMEOUT_SECONDS)

    with Session(migrated_engine) as session:
        runs = session.scalar(
            select(func.count()).select_from(Job).where(Job.project_id == first.project_id)
        )
    assert runs == 1
