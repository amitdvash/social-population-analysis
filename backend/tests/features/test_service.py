import logging
from datetime import UTC, datetime, timedelta

import pytest
from fakeredis import FakeServer
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.features import service
from src.features.constants import FeatureStatus
from src.features.models import FeatureToggle
from src.jobs import tasks as jobs_tasks
from src.jobs.constants import RESUMABLE_QUEUED_AFTER, JobQueue, JobStatus
from src.jobs.exceptions import QueueUnavailableError
from src.jobs.models import Job
from src.jobs.types import SystemJobContext
from tests.features import handlers
from tests.features.conftest import DEMO
from tests.features.helpers import add_setup_job, set_toggle
from tests.jobs.helpers import queued_jobs

DEMO_SETUP = DEMO.setup
assert DEMO_SETUP is not None


pytestmark = pytest.mark.usefixtures("demo_feature")


def setup_jobs(session: Session) -> list[Job]:
    return list(session.scalars(select(Job).where(Job.type == DEMO_SETUP.job_type)))


def test_turning_on_a_feature_that_needs_setup_queues_its_setup_job(
    db_session: Session, redis_server: FakeServer, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="src.features.service"):
        state = service.set_enabled(db_session, "demo", True, actor="user 7")

    [job] = setup_jobs(db_session)
    assert (job.project_id, job.requested_by, job.status) == (None, None, JobStatus.QUEUED)
    [queued] = queued_jobs(redis_server, JobQueue.HEAVY)
    assert queued.args == (job.id, 1)
    assert state.status is FeatureStatus.SETTING_UP
    assert "Feature demo turned on by user 7" in caplog.messages


def test_turning_it_on_again_while_its_setup_runs_queues_nothing_more(
    db_session: Session, redis_server: FakeServer
) -> None:
    service.set_enabled(db_session, "demo", True, actor="user 7")
    service.set_enabled(db_session, "demo", True, actor="user 8")

    assert len(setup_jobs(db_session)) == 1


def test_turning_it_on_again_after_a_failed_setup_retries_it(
    db_session: Session, redis_server: FakeServer
) -> None:
    set_toggle(db_session, "demo", True)
    add_setup_job(db_session, DEMO_SETUP.job_type, JobStatus.FAILED)

    state = service.set_enabled(db_session, "demo", True, actor="user 7")

    assert len(setup_jobs(db_session)) == 2
    assert state.status is FeatureStatus.SETTING_UP


def test_a_setup_job_queued_too_long_is_queued_again_and_its_old_entry_does_nothing(
    db_session: Session,
    redis_server: FakeServer,
    task_sessions: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(handlers, "SessionLocal", lambda: jobs_tasks.SessionLocal())
    set_toggle(db_session, "demo", True)
    waiting = add_setup_job(
        db_session,
        DEMO_SETUP.job_type,
        JobStatus.QUEUED,
        queued_at=datetime.now(UTC) - RESUMABLE_QUEUED_AFTER - timedelta(minutes=1),
    )

    state = service.set_enabled(db_session, "demo", True, actor="user 7")

    assert state.status is FeatureStatus.SETTING_UP
    assert setup_jobs(db_session) == [waiting]
    db_session.refresh(waiting)
    assert waiting.attempt == 2
    [queued] = queued_jobs(redis_server, JobQueue.HEAVY)
    assert queued.args == (waiting.id, 2)
    # The old entry reaches a worker after all: its attempt no longer matches.
    jobs_tasks.run_job(waiting.id, 1)
    assert handlers.received == []
    jobs_tasks.run_job(waiting.id, 2)
    assert len(handlers.received) == 1
    db_session.expire_all()
    assert db_session.get_one(Job, waiting.id).status == JobStatus.SUCCEEDED


def test_a_recently_queued_setup_job_is_left_alone(
    db_session: Session, redis_server: FakeServer
) -> None:
    set_toggle(db_session, "demo", True)
    waiting = add_setup_job(db_session, DEMO_SETUP.job_type, JobStatus.QUEUED)

    service.set_enabled(db_session, "demo", True, actor="user 7")

    db_session.refresh(waiting)
    assert (setup_jobs(db_session), waiting.attempt) == ([waiting], 1)
    assert queued_jobs(redis_server, JobQueue.HEAVY) == []


def test_a_feature_with_nothing_to_set_up_is_ready_at_once(
    db_session: Session, redis_server: FakeServer
) -> None:
    state = service.set_enabled(db_session, "topics", True, actor="user 7")

    assert state.status is FeatureStatus.READY
    assert queued_jobs(redis_server, JobQueue.HEAVY) == []


def test_turning_a_feature_off_and_on_again_keeps_its_setup(
    db_session: Session, redis_server: FakeServer
) -> None:
    set_toggle(db_session, "demo", True, setup_version=DEMO_SETUP.version)

    off = service.set_enabled(db_session, "demo", False, actor="user 7")
    on = service.set_enabled(db_session, "demo", True, actor="user 7")

    assert (off.status, on.status) == (FeatureStatus.OFF, FeatureStatus.READY)
    assert setup_jobs(db_session) == []


def test_the_setup_job_runs_without_a_project_and_makes_the_feature_ready(
    db_session: Session,
    redis_server: FakeServer,
    task_sessions: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The handler opens its own session, like a real one; keep it on the test's connection.
    monkeypatch.setattr(handlers, "SessionLocal", lambda: jobs_tasks.SessionLocal())
    state = service.set_enabled(db_session, "demo", True, actor="user 7")
    assert state.setup_job is not None

    jobs_tasks.run_job(state.setup_job.id, 1)

    # The job wrote in sessions of its own.
    db_session.expire_all()
    [context] = handlers.received
    assert type(context) is SystemJobContext
    assert context.job_id == state.setup_job.id
    job = db_session.get_one(Job, state.setup_job.id)
    assert (job.status, job.progress_done, job.progress_total) == (JobStatus.SUCCEEDED, 1, 1)
    assert db_session.get_one(FeatureToggle, "demo").setup_version == DEMO_SETUP.version
    assert [s.status for s in service.list_states(db_session) if s.feature.key == "demo"] == [
        FeatureStatus.READY
    ]


def test_without_redis_the_feature_stays_on_and_shows_the_failed_setup(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    redis_server: FakeServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def unreachable(*args: object, **kwargs: object) -> None:
        raise RedisConnectionError()

    monkeypatch.setattr("rq.Queue.enqueue", unreachable)

    with (
        caplog.at_level(logging.INFO, logger="src.features.service"),
        pytest.raises(QueueUnavailableError),
    ):
        service.set_enabled(db_session, "demo", True, actor="user 7")

    assert "Feature demo turned on by user 7" in caplog.messages
    [state] = [s for s in service.list_states(db_session) if s.feature.key == "demo"]
    assert state.status is FeatureStatus.NEEDS_SETUP
    assert state.reason == f"The setup failed: {QueueUnavailableError.MESSAGE}"
