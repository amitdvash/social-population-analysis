"""Resuming an interrupted, failed or long-queued job (#67)."""

import logging
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.config import settings
from src.jobs import runner
from src.jobs.constants import JobQueue, JobStatus
from src.jobs.exceptions import ActiveJobLimitError, JobNotResumableError, QueueUnavailableError
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.jobs import handlers
from tests.jobs.helpers import PARAMS, queued_jobs
from tests.projects.helpers import add_to_project

pytestmark = pytest.mark.usefixtures("job_types", "redis_server")


@pytest.fixture(autouse=True)
def limit_of_two(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 2)


def enqueue(session: Session, access: ProjectAccess, job_type: str = "record") -> Job:
    return runner.enqueue(session, access, job_type, PARAMS)


def db_now(session: Session) -> datetime:
    """The database's now(): the test's transaction start, so it is the same all test long."""
    return session.execute(select(func.now())).scalar_one()


def set_state(session: Session, job: Job, status: JobStatus, **values: object) -> Job:
    job.status = status
    for name, value in values.items():
        setattr(job, name, value)
    session.commit()
    return job


def failed_job(session: Session, access: ProjectAccess) -> Job:
    return set_state(
        session,
        enqueue(session, access),
        JobStatus.FAILED,
        error_code="internal_error",
        error_message="The job failed unexpectedly.",
        finished_at=db_now(session),
    )


def test_resuming_a_failed_job_requeues_it_at_the_next_attempt(
    db_session: Session,
    access: ProjectAccess,
    redis_server: FakeServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    job = failed_job(db_session, access)
    job.queued_at = db_now(db_session) - timedelta(days=1)
    db_session.commit()

    resumed, requester = runner.resume(db_session, access, job.id)

    db_session.refresh(job)
    assert resumed.id == job.id
    assert requester.id == access.user.id
    assert (job.status, job.attempt) == (JobStatus.QUEUED, 2)
    assert (job.error_code, job.error_message, job.finished_at) == (None, None, None)
    assert job.queued_at == db_now(db_session)
    assert [queued.args for queued in queued_jobs(redis_server, JobQueue.LIGHT)] == [
        (job.id, 1),
        (job.id, 2),
    ]
    fields = f"project {access.project_id}, type record, attempt 2"
    assert f"Job {job.id} resumed: {fields}" in caplog.text


def test_an_interrupted_job_can_be_resumed(db_session: Session, access: ProjectAccess) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.INTERRUPTED)

    resumed, _ = runner.resume(db_session, access, job.id)

    assert (resumed.status, resumed.attempt) == (JobStatus.QUEUED, 2)


def test_a_running_job_whose_worker_died_can_be_resumed(
    db_session: Session, access: ProjectAccess
) -> None:
    job = set_state(
        db_session,
        enqueue(db_session, access),
        JobStatus.RUNNING,
        heartbeat_at=db_now(db_session) - timedelta(minutes=16),
    )

    resumed, _ = runner.resume(db_session, access, job.id)

    assert (resumed.status, resumed.attempt) == (JobStatus.QUEUED, 2)


def test_a_job_queued_over_an_hour_ago_can_be_resumed_even_at_the_limit(
    db_session: Session, access: ProjectAccess
) -> None:
    # Queued but never put on the queue: it already counts, so resuming adds nothing.
    job = enqueue(db_session, access)
    enqueue(db_session, access)
    set_state(db_session, job, JobStatus.QUEUED, queued_at=db_now(db_session) - timedelta(hours=2))

    resumed, _ = runner.resume(db_session, access, job.id)

    assert (resumed.status, resumed.attempt, resumed.queued_at) == (
        JobStatus.QUEUED,
        2,
        db_now(db_session),
    )


@pytest.mark.parametrize(
    ("status", "heartbeat_age"),
    [
        (JobStatus.QUEUED, None),
        (JobStatus.RUNNING, timedelta(minutes=14)),
        (JobStatus.SUCCEEDED, None),
    ],
)
def test_a_fresh_queued_a_running_or_a_succeeded_job_is_not_resumable(
    db_session: Session,
    access: ProjectAccess,
    redis_server: FakeServer,
    status: JobStatus,
    heartbeat_age: timedelta | None,
) -> None:
    heartbeat_at = None if heartbeat_age is None else db_now(db_session) - heartbeat_age
    job = set_state(db_session, enqueue(db_session, access), status, heartbeat_at=heartbeat_at)

    with pytest.raises(JobNotResumableError) as raised:
        runner.resume(db_session, access, job.id)

    assert (raised.value.status_code, raised.value.code) == (409, "job_not_resumable")
    db_session.rollback()
    db_session.refresh(job)
    assert (job.status, job.attempt) == (status, 1)
    assert len(queued_jobs(redis_server, JobQueue.LIGHT)) == 1


def test_resuming_over_the_active_job_limit_is_refused(
    db_session: Session, access: ProjectAccess
) -> None:
    job = failed_job(db_session, access)
    enqueue(db_session, access)
    enqueue(db_session, access)

    with pytest.raises(ActiveJobLimitError):
        runner.resume(db_session, access, job.id)

    db_session.rollback()
    db_session.refresh(job)
    assert (job.status, job.attempt) == (JobStatus.FAILED, 1)


@pytest.fixture
def colleague_access(db_session: Session, project: Project) -> ProjectAccess:
    colleague = make_user(db_session, email="colleague@lab.example")
    add_to_project(db_session, project, colleague)
    return ProjectAccess(project_id=project.id, user=colleague, role=ProjectRole.MEMBER)


def test_resuming_another_member_s_job_is_refused_when_they_are_at_the_limit(
    db_session: Session, access: ProjectAccess, colleague_access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.INTERRUPTED)
    enqueue(db_session, access)
    enqueue(db_session, access)

    with pytest.raises(ActiveJobLimitError):
        runner.resume(db_session, colleague_access, job.id)

    db_session.rollback()
    db_session.refresh(job)
    assert (job.status, job.attempt) == (JobStatus.INTERRUPTED, 1)


def test_resuming_another_member_s_job_ignores_the_resuming_member_s_own_jobs(
    db_session: Session, access: ProjectAccess, colleague_access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.INTERRUPTED)
    enqueue(db_session, colleague_access)
    enqueue(db_session, colleague_access)

    resumed, requester = runner.resume(db_session, colleague_access, job.id)

    # requested_by stays the user who started the job, whom the job counts toward.
    assert (resumed.status, resumed.requested_by, requester.id) == (
        JobStatus.QUEUED,
        access.user.id,
        access.user.id,
    )


def test_resuming_with_redis_unreachable_records_the_new_attempt_as_failed(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    job = failed_job(db_session, access)
    redis_server.connected = False

    with pytest.raises(QueueUnavailableError):
        runner.resume(db_session, access, job.id)

    db_session.refresh(job)
    assert (job.status, job.attempt, job.error_code) == (
        JobStatus.FAILED,
        2,
        QueueUnavailableError.code,
    )


@pytest.mark.usefixtures("task_sessions")
def test_a_resumed_run_skips_finished_batches_and_continues_the_progress(
    db_session: Session, access: ProjectAccess, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(handlers, "crash_at_batch", 2)
    job = enqueue(db_session, access, "write_batches")
    run_job(job.id, 1)
    db_session.refresh(job)
    assert job.status == JobStatus.FAILED

    monkeypatch.setattr(handlers, "crash_at_batch", None)
    runner.resume(db_session, access, job.id)
    run_job(job.id, 2)

    db_session.refresh(job)
    assert job.status == JobStatus.SUCCEEDED
    assert handlers.processed_batches == [0, 1, 2]
    assert (job.progress_done, job.progress_total) == (3, 3)


def resume_url(project_id: int, job_id: int) -> str:
    return f"/api/projects/{project_id}/jobs/{job_id}/resume"


def test_a_member_resumes_a_job_through_the_endpoint(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = failed_job(db_session, access)
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)
    log_in(client, "member@lab.example")

    response = client.post(resume_url(project.id, job.id))

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["status"], body["error"], body["finished_at"]) == (
        job.id,
        "queued",
        None,
        None,
    )
    assert body["requested_by"]["user_id"] == access.user.id


def test_the_endpoint_returns_409_for_a_job_that_is_not_resumable(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.SUCCEEDED)
    log_in(client, "owner@lab.example")

    response = client.post(resume_url(project.id, job.id))

    assert response.status_code == 409
    assert response.json()["code"] == "job_not_resumable"


def test_a_non_member_cannot_resume_a_job(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = failed_job(db_session, access)
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.post(resume_url(project.id, job.id)).status_code == 403
