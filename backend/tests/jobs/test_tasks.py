import logging

import pytest
from sqlalchemy.orm import Session

from src.config import settings
from src.jobs import runner
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects.types import ProjectAccess
from tests.jobs import handlers
from tests.jobs.helpers import PARAMS, PARAMS_JSON

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")


def enqueue(session: Session, access: ProjectAccess, job_type: str) -> Job:
    return runner.enqueue(session, access, job_type, PARAMS)


def run(session: Session, job: Job, attempt: int = 1) -> Job:
    """Run the job as a worker would, then reload it as the API would."""
    run_job(job.id, attempt)
    session.refresh(job)
    return job


def test_a_job_whose_handler_returns_succeeds(db_session: Session, access: ProjectAccess) -> None:
    job = run(db_session, enqueue(db_session, access, "record"))

    assert job.status == JobStatus.SUCCEEDED
    assert job.started_at is not None
    assert job.finished_at is not None
    assert (job.error_code, job.error_message) == (None, None)


def test_each_transition_is_logged_with_the_job_s_project_type_and_attempt(
    db_session: Session, access: ProjectAccess, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    job = run(db_session, enqueue(db_session, access, "record"))

    fields = f"project {access.project_id}, type record, attempt 1"
    assert f"Job {job.id} started: {fields}" in caplog.text
    assert f"Job {job.id} succeeded: {fields}" in caplog.text


def test_the_handler_gets_the_job_s_context(db_session: Session, access: ProjectAccess) -> None:
    job = run(db_session, enqueue(db_session, access, "record"))

    [context] = handlers.received
    assert (context.job_id, context.project_id, context.params) == (
        job.id,
        access.project_id,
        PARAMS_JSON,
    )
    assert context.run_dir == settings.data_dir / "results" / f"job_{job.id}"


def test_progress_the_handler_reports_is_stored(db_session: Session, access: ProjectAccess) -> None:
    job = run(db_session, enqueue(db_session, access, "progress"))

    assert (job.progress_done, job.progress_total) == (2, 5)
    assert job.status == JobStatus.SUCCEEDED


def test_a_domain_error_fails_the_job_with_its_code_and_message(
    db_session: Session, access: ProjectAccess
) -> None:
    job = run(db_session, enqueue(db_session, access, "app_error"))

    assert job.status == JobStatus.FAILED
    assert (job.error_code, job.error_message) == ("invalid_prompt", "The prompt has no questions.")
    assert job.finished_at is not None


def test_an_unexpected_error_fails_the_job_without_revealing_details(
    db_session: Session, access: ProjectAccess, caplog: pytest.LogCaptureFixture
) -> None:
    job = run(db_session, enqueue(db_session, access, "crash"))

    assert job.status == JobStatus.FAILED
    assert (job.error_code, job.error_message) == ("internal_error", "The job failed unexpectedly.")
    # The detail is kept for the developer, in the worker log only.
    assert handlers.INTERNAL_DETAIL in caplog.text


def test_a_job_that_times_out_fails_with_job_timeout(
    db_session: Session, access: ProjectAccess
) -> None:
    job = run(db_session, enqueue(db_session, access, "time_out"))

    assert job.status == JobStatus.FAILED
    assert job.error_code == "job_timeout"


def test_a_second_delivery_of_the_same_job_does_nothing(
    db_session: Session, access: ProjectAccess
) -> None:
    job = run(db_session, enqueue(db_session, access, "record"))
    finished_at = job.finished_at

    job = run(db_session, job)

    assert len(handlers.received) == 1
    assert (job.status, job.finished_at) == (JobStatus.SUCCEEDED, finished_at)


def test_a_worker_for_another_attempt_does_nothing(
    db_session: Session, access: ProjectAccess
) -> None:
    job = run(db_session, enqueue(db_session, access, "record"), attempt=2)

    assert handlers.received == []
    assert (job.status, job.started_at) == (JobStatus.QUEUED, None)
