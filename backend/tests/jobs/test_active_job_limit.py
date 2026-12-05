import pytest
from fakeredis import FakeServer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.config import settings
from src.jobs import runner
from src.jobs.constants import JobQueue, JobStatus
from src.jobs.exceptions import ActiveJobLimitError
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import make_user
from tests.jobs.helpers import PARAMS, queued_jobs

pytestmark = pytest.mark.usefixtures("job_types", "redis_server")


@pytest.fixture(autouse=True)
def limit_of_two(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 2)


def enqueue(session: Session, access: ProjectAccess) -> Job:
    return runner.enqueue(session, access, "record", PARAMS)


def set_status(session: Session, job: Job, status: JobStatus) -> None:
    job.status = status
    session.commit()


def test_a_job_beyond_the_limit_is_refused_and_not_recorded(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    enqueue(db_session, access)
    enqueue(db_session, access)

    with pytest.raises(ActiveJobLimitError) as raised:
        enqueue(db_session, access)

    assert raised.value.status_code == 409
    assert raised.value.code == "active_job_limit_reached"
    assert raised.value.details == {"limit": 2}
    db_session.rollback()
    assert db_session.scalar(select(func.count()).select_from(Job)) == 2
    assert len(queued_jobs(redis_server, JobQueue.LIGHT)) == 2


def test_running_jobs_count_toward_the_limit(db_session: Session, access: ProjectAccess) -> None:
    set_status(db_session, enqueue(db_session, access), JobStatus.RUNNING)
    enqueue(db_session, access)

    with pytest.raises(ActiveJobLimitError):
        enqueue(db_session, access)


@pytest.mark.parametrize("finished", [JobStatus.SUCCEEDED, JobStatus.FAILED])
def test_a_finished_job_frees_its_place(
    db_session: Session, access: ProjectAccess, finished: JobStatus
) -> None:
    first = enqueue(db_session, access)
    enqueue(db_session, access)
    set_status(db_session, first, finished)

    enqueue(db_session, access)


def test_jobs_in_every_project_count_toward_one_limit(
    db_session: Session, access: ProjectAccess, owner: User
) -> None:
    other_project = projects_service.create_project(db_session, owner, "Other")
    other_access = ProjectAccess(project_id=other_project.id, user=owner, role=ProjectRole.OWNER)
    enqueue(db_session, access)
    enqueue(db_session, other_access)

    with pytest.raises(ActiveJobLimitError):
        enqueue(db_session, access)


def test_another_user_s_jobs_do_not_count(
    db_session: Session, access: ProjectAccess, project: Project
) -> None:
    colleague = make_user(db_session, email="colleague@lab.example")
    colleague_access = ProjectAccess(project_id=project.id, user=colleague, role=ProjectRole.MEMBER)
    enqueue(db_session, access)
    enqueue(db_session, access)

    enqueue(db_session, colleague_access)


def test_the_limit_comes_from_the_setting(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 1)
    enqueue(db_session, access)

    with pytest.raises(ActiveJobLimitError) as raised:
        enqueue(db_session, access)

    assert raised.value.details == {"limit": 1}
