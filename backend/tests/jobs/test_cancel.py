"""Cancelling a queued or running job (#104)."""

import logging
from datetime import timedelta

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.config import settings
from src.jobs import runner, service
from src.jobs.constants import JobQueue, JobStatus
from src.jobs.dao import JobDAO
from src.jobs.exceptions import JobNotCancellableError, JobNotFoundError, JobNotResumableError
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.jobs import handlers
from tests.jobs.helpers import db_now, enqueue, queued_jobs
from tests.projects.helpers import add_to_project

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")


def set_state(session: Session, job: Job, status: JobStatus, **values: object) -> Job:
    job.status = status
    for name, value in values.items():
        setattr(job, name, value)
    session.commit()
    return job


def running_job(session: Session, access: ProjectAccess) -> Job:
    return set_state(
        session, enqueue(session, access), JobStatus.RUNNING, heartbeat_at=db_now(session)
    )


def test_cancelling_a_queued_job_marks_it_cancelled(
    db_session: Session, access: ProjectAccess, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    job = enqueue(db_session, access)

    cancelled, requester = service.cancel_job(db_session, access, job.id)

    assert (cancelled.id, requester.id) == (job.id, access.user.id)
    db_session.refresh(job)
    assert (job.status, job.attempt, job.finished_at) == (
        JobStatus.CANCELLED,
        1,
        db_now(db_session),
    )
    fields = f"project {access.project_id}, type record, attempt 1"
    assert f"Job {job.id} cancelled by user {access.user.id}: {fields}" in caplog.text


def test_a_cancelled_queued_job_stays_on_the_queue_but_never_runs(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    job = enqueue(db_session, access)
    service.cancel_job(db_session, access, job.id)
    assert [queued.args for queued in queued_jobs(redis_server, JobQueue.LIGHT)] == [(job.id, 1)]

    run_job(job.id, 1)

    assert handlers.received == []
    db_session.refresh(job)
    assert (job.status, job.started_at) == (JobStatus.CANCELLED, None)


def test_cancelling_a_running_job_stops_it_at_its_next_progress_report(
    db_session: Session, access: ProjectAccess, caplog: pytest.LogCaptureFixture
) -> None:
    job = enqueue(db_session, access, "report_twice")
    handlers.between_reports = lambda: service.cancel_job(db_session, access, job.id)

    run_job(job.id, 1)

    # The second report raised JobSupersededError, so the handler never got past it.
    assert handlers.received == []
    assert f"Job {job.id} attempt 1 stopped before its next batch" in caplog.text
    db_session.refresh(job)
    assert (job.status, job.progress_done, job.error_code) == (JobStatus.CANCELLED, 1, None)
    assert job.finished_at is not None


def test_a_job_resumed_after_cancel_read_it_is_still_cancelled(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = set_state(
        db_session,
        enqueue(db_session, access),
        JobStatus.QUEUED,
        queued_at=db_now(db_session) - timedelta(hours=2),
    )
    find_job = service._find_job

    def find_then_resume(session: Session, project_id: int, job_id: int) -> tuple[Job, User]:
        found = find_job(session, project_id, job_id)
        # Another member resumes the long-queued job between cancel's read and its update.
        JobDAO(session).requeue_if_resumable(job_id, 1)
        return found

    monkeypatch.setattr(service, "_find_job", find_then_resume)

    cancelled, _ = service.cancel_job(db_session, access, job.id)

    assert (cancelled.status, cancelled.attempt) == (JobStatus.CANCELLED, 2)


def test_record_progress_reports_that_a_cancelled_job_matched_no_row(
    db_session: Session, access: ProjectAccess
) -> None:
    job = running_job(db_session, access)
    assert service.record_progress(db_session, job.id, 1, 1, None) is True

    service.cancel_job(db_session, access, job.id)

    assert service.record_progress(db_session, job.id, 1, 2, None) is False
    db_session.refresh(job)
    assert job.progress_done == 1


@pytest.mark.parametrize("cancelled_status", [JobStatus.QUEUED, JobStatus.RUNNING])
def test_a_cancelled_job_frees_its_place_under_the_active_job_limit(
    db_session: Session,
    access: ProjectAccess,
    monkeypatch: pytest.MonkeyPatch,
    cancelled_status: JobStatus,
) -> None:
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 2)
    first = set_state(db_session, enqueue(db_session, access), cancelled_status)
    enqueue(db_session, access)

    service.cancel_job(db_session, access, first.id)

    enqueue(db_session, access)


@pytest.mark.parametrize(
    "status",
    [JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.INTERRUPTED, JobStatus.CANCELLED],
)
def test_a_job_that_is_not_queued_or_running_cannot_be_cancelled(
    db_session: Session, access: ProjectAccess, status: JobStatus
) -> None:
    job = set_state(db_session, enqueue(db_session, access), status)

    with pytest.raises(JobNotCancellableError) as raised:
        service.cancel_job(db_session, access, job.id)

    assert (raised.value.status_code, raised.value.code) == (409, "job_not_cancellable")
    db_session.rollback()
    db_session.refresh(job)
    assert job.status == status


def test_a_running_job_whose_worker_died_is_interrupted_not_cancelled(
    db_session: Session, access: ProjectAccess
) -> None:
    job = set_state(
        db_session,
        enqueue(db_session, access),
        JobStatus.RUNNING,
        heartbeat_at=db_now(db_session) - timedelta(minutes=16),
    )

    with pytest.raises(JobNotCancellableError):
        service.cancel_job(db_session, access, job.id)

    db_session.rollback()
    db_session.refresh(job)
    assert job.status == JobStatus.INTERRUPTED


def test_a_job_in_another_project_is_not_found(
    db_session: Session, access: ProjectAccess, owner: User
) -> None:
    job = enqueue(db_session, access)
    other_project = projects_service.create_project(db_session, owner, "Other")

    other_access = ProjectAccess(project_id=other_project.id, user=owner, role=ProjectRole.OWNER)

    with pytest.raises(JobNotFoundError):
        service.cancel_job(db_session, other_access, job.id)

    db_session.refresh(job)
    assert job.status == JobStatus.QUEUED


def test_a_cancelled_job_cannot_be_resumed(db_session: Session, access: ProjectAccess) -> None:
    job = enqueue(db_session, access)
    service.cancel_job(db_session, access, job.id)

    with pytest.raises(JobNotResumableError):
        runner.resume(db_session, access, job.id)


def cancel_url(project_id: int, job_id: int) -> str:
    return f"/api/projects/{project_id}/jobs/{job_id}/cancel"


def test_a_member_cancels_a_running_job_through_the_endpoint(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = running_job(db_session, access)
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)
    log_in(client, "member@lab.example")

    response = client.post(cancel_url(project.id, job.id))

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["status"], body["error"]) == (job.id, "cancelled", None)
    assert body["finished_at"] is not None
    assert body["requested_by"]["user_id"] == access.user.id


def test_the_endpoint_returns_409_for_a_finished_job(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.SUCCEEDED)
    log_in(client, "owner@lab.example")

    response = client.post(cancel_url(project.id, job.id))

    assert response.status_code == 409
    assert response.json() == {
        "code": "job_not_cancellable",
        "message": "Only a queued or running job can be cancelled.",
        "details": None,
    }


def test_the_endpoint_returns_409_when_resuming_a_cancelled_job(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.CANCELLED)
    log_in(client, "owner@lab.example")

    response = client.post(f"/api/projects/{project.id}/jobs/{job.id}/resume")

    assert response.status_code == 409
    assert response.json()["code"] == "job_not_resumable"


def test_a_non_member_cannot_cancel_a_job(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = enqueue(db_session, access)
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.post(cancel_url(project.id, job.id)).status_code == 403
    db_session.refresh(job)
    assert job.status == JobStatus.QUEUED
