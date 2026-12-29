"""Stopping a queued or running job so it can be resumed later (#222)."""

import logging
from datetime import timedelta

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.config import settings
from src.jobs import runner, service
from src.jobs.constants import JobQueue, JobStatus
from src.jobs.exceptions import JobNotStoppableError, JobStillStoppingError
from src.jobs.tasks import run_job
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.jobs import handlers
from tests.jobs.helpers import db_now, enqueue, queued_jobs, running_job, set_state
from tests.projects.helpers import add_to_project

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")


def test_stopping_a_running_job_stops_it_at_its_next_progress_report(
    db_session: Session, access: ProjectAccess, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    job = enqueue(db_session, access, "report_twice")
    handlers.between_reports = lambda: service.stop_job(db_session, access, job.id)

    run_job(job.id, 1)

    assert handlers.received == []
    assert f"Job {job.id} stopped by user {access.user.id}" in caplog.text
    db_session.refresh(job)
    # The batch it was on when the stop came is saved, so it counts.
    assert (job.status, job.progress_done, job.error_code) == (JobStatus.STOPPED, 2, None)
    assert job.finished_at is not None
    # Its worker has exited, so nothing writes to the run directory any more.
    assert job.heartbeat_at is None


def test_a_stopped_job_resumes_at_its_next_attempt_once_its_worker_exited(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    job = enqueue(db_session, access, "report_twice")
    handlers.between_reports = lambda: service.stop_job(db_session, access, job.id)
    run_job(job.id, 1)

    resumed, _ = runner.resume(db_session, access, job.id)

    assert (resumed.status, resumed.attempt, resumed.finished_at) == (JobStatus.QUEUED, 2, None)
    assert (job.id, 2) in [queued.args for queued in queued_jobs(redis_server, JobQueue.LIGHT)]


def test_a_stopped_job_whose_worker_is_still_in_its_batch_cannot_resume_yet(
    db_session: Session, access: ProjectAccess
) -> None:
    job = running_job(db_session, access)
    service.stop_job(db_session, access, job.id)

    with pytest.raises(JobStillStoppingError) as raised:
        runner.resume(db_session, access, job.id)

    assert (raised.value.status_code, raised.value.code) == (409, "job_still_stopping")
    db_session.rollback()
    db_session.refresh(job)
    assert (job.status, job.attempt) == (JobStatus.STOPPED, 1)


def test_a_stopped_job_whose_worker_died_resumes_after_the_stale_time(
    db_session: Session, access: ProjectAccess
) -> None:
    job = set_state(
        db_session,
        enqueue(db_session, access),
        JobStatus.STOPPED,
        heartbeat_at=db_now(db_session) - timedelta(minutes=16),
    )

    resumed, _ = runner.resume(db_session, access, job.id)

    assert (resumed.status, resumed.attempt) == (JobStatus.QUEUED, 2)


def test_a_queued_job_stopped_after_a_resume_can_resume_again(
    db_session: Session, access: ProjectAccess
) -> None:
    job = set_state(
        db_session,
        enqueue(db_session, access),
        JobStatus.INTERRUPTED,
        heartbeat_at=db_now(db_session),
    )
    runner.resume(db_session, access, job.id)
    service.stop_job(db_session, access, job.id)

    resumed, _ = runner.resume(db_session, access, job.id)

    assert (resumed.status, resumed.attempt) == (JobStatus.QUEUED, 3)


def test_a_stopped_job_frees_its_place_under_the_active_job_limit(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 2)
    first = running_job(db_session, access)
    enqueue(db_session, access)

    service.stop_job(db_session, access, first.id)

    enqueue(db_session, access)


@pytest.mark.parametrize(
    "status",
    [
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.INTERRUPTED,
        JobStatus.CANCELLED,
        JobStatus.STOPPED,
    ],
)
def test_a_job_that_is_not_queued_or_running_cannot_be_stopped(
    db_session: Session, access: ProjectAccess, status: JobStatus
) -> None:
    job = set_state(db_session, enqueue(db_session, access), status)

    with pytest.raises(JobNotStoppableError) as raised:
        service.stop_job(db_session, access, job.id)

    assert (raised.value.status_code, raised.value.code) == (409, "job_not_stoppable")
    db_session.rollback()
    db_session.refresh(job)
    assert job.status == status


def stop_url(project_id: int, job_id: int) -> str:
    return f"/api/projects/{project_id}/jobs/{job_id}/stop"


def test_a_member_stops_a_running_job_and_resumes_it_through_the_endpoints(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = running_job(db_session, access)
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)
    log_in(client, "member@lab.example")
    resume_url = f"/api/projects/{project.id}/jobs/{job.id}/resume"

    stopped = client.post(stop_url(project.id, job.id))
    too_early = client.post(resume_url)
    service.record_stopped_worker_exit(db_session, job.id, 1)
    resumed = client.post(resume_url)

    assert stopped.status_code == 200
    assert (stopped.json()["status"], stopped.json()["error"]) == ("stopped", None)
    assert too_early.status_code == 409
    assert too_early.json()["code"] == "job_still_stopping"
    assert resumed.status_code == 200
    assert (resumed.json()["status"], resumed.json()["attempt"]) == ("queued", 2)


def test_the_endpoint_returns_409_for_a_finished_job(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.SUCCEEDED)
    log_in(client, "owner@lab.example")

    response = client.post(stop_url(project.id, job.id))

    assert response.status_code == 409
    assert response.json() == {
        "code": "job_not_stoppable",
        "message": "Only a queued or running job can be stopped.",
        "details": None,
    }


def test_a_non_member_cannot_stop_a_job(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = enqueue(db_session, access)
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.post(stop_url(project.id, job.id)).status_code == 403
    db_session.refresh(job)
    assert job.status == JobStatus.QUEUED
