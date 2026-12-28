"""A run that stops because a person must act, e.g. on a used-up quota (#241)."""

import logging

import pytest
from sqlalchemy.orm import Session

from src.jobs import runner, service
from src.jobs.constants import JobStatus
from src.jobs.tasks import run_job
from src.projects.types import ProjectAccess
from tests.jobs import handlers
from tests.jobs.helpers import enqueue

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")


def test_the_run_stops_with_the_reason_and_frees_its_worker(
    db_session: Session, access: ProjectAccess, caplog: pytest.LogCaptureFixture
) -> None:
    job = enqueue(db_session, access, "run_out_of_quota")
    other = enqueue(db_session, access, "record")

    run_job(job.id, 1)
    run_job(other.id, 1)

    db_session.refresh(job)
    db_session.refresh(other)
    assert (job.status, job.error_code, job.error_message) == (
        JobStatus.STOPPED,
        "test_quota_used_up",
        "Your account reached its limit.",
    )
    assert (job.progress_done, job.heartbeat_at) == (1, None)
    assert job.finished_at is not None
    [attempt] = service.list_attempts(db_session, job.id)
    assert (attempt.attempt.outcome, attempt.attempt.ended_at) == ("stopped", job.finished_at)
    assert other.status == JobStatus.SUCCEEDED
    [record] = [record for record in caplog.records if record.levelno >= logging.WARNING]
    assert (record.levelname, record.exc_info) == ("WARNING", None)


def test_the_run_can_be_resumed_right_away(db_session: Session, access: ProjectAccess) -> None:
    job = enqueue(db_session, access, "run_out_of_quota")
    run_job(job.id, 1)

    resumed, _ = runner.resume(db_session, access, job.id)

    assert (resumed.status, resumed.attempt) == (JobStatus.QUEUED, 2)
    assert (resumed.error_code, resumed.error_message) == (None, None)


@pytest.mark.parametrize("status", [JobStatus.STOPPED, JobStatus.CANCELLED])
def test_a_run_that_a_user_ended_first_keeps_what_the_user_chose(
    db_session: Session, access: ProjectAccess, status: JobStatus
) -> None:
    end = service.stop_job if status == JobStatus.STOPPED else service.cancel_job
    job = enqueue(db_session, access, "run_out_of_quota")
    handlers.between_reports = lambda: end(db_session, access, job.id)

    run_job(job.id, 1)

    db_session.refresh(job)
    assert (job.status, job.error_code) == (status, None)
    # A stopped one can be resumed at once, since its worker wrote nothing more.
    assert (job.heartbeat_at is None) == (status == JobStatus.STOPPED)
