"""Deleting a finished or cancelled job, with its result files (#208)."""

import logging
import shutil
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.models import User
from src.config import settings
from src.jobs import runner, service
from src.jobs.constants import JobStatus
from src.jobs.dao import JobDAO
from src.jobs.exceptions import (
    JobNotDeletableError,
    JobNotFoundError,
    JobNotResumableError,
    JobStillStoppingError,
)
from src.jobs.models import Job, JobAttempt
from src.jobs.tasks import run_job
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project, ProjectMember
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.db import LOCK_WAIT_TIMEOUT_SECONDS, wait_until_a_connection_waits_for_a_lock
from tests.jobs import handlers
from tests.jobs.helpers import PARAMS_JSON, TITLE, db_now, enqueue, running_job, set_state
from tests.projects.helpers import add_to_project

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")

OWNER_EMAIL = "owner@lab.example"
MEMBER_EMAIL = "member@lab.example"
TEMPORARY_FILE = f"part-00001.parquet.{'0' * 32}.tmp"


@pytest.fixture(autouse=True)
def results_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    return tmp_path / "results"


def write_results(job: Job) -> Path:
    """Write a run directory with a finished batch and what an interrupted publish leaves."""
    run_dir = service.run_directory(job.id)
    run_dir.mkdir(parents=True)
    for name in ("metadata.json", "part-00000.parquet", TEMPORARY_FILE):
        (run_dir / name).write_text("data")
    return run_dir


def ended_job(
    session: Session, access: ProjectAccess, status: JobStatus = JobStatus.SUCCEEDED
) -> Job:
    job = set_state(session, enqueue(session, access), status)
    write_results(job)
    return job


def is_stored(session: Session, job_id: int) -> bool:
    """Whether the database still holds the job; fails if it holds only part of it."""
    jobs = session.scalar(select(func.count()).select_from(Job).where(Job.id == job_id))
    attempts = session.scalar(
        select(func.count()).select_from(JobAttempt).where(JobAttempt.job_id == job_id)
    )
    assert bool(jobs) == bool(attempts)
    return bool(jobs)


def job_url(project: Project, job_id: int) -> str:
    return f"/api/projects/{project.id}/jobs/{job_id}"


@pytest.mark.parametrize("status", [JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED])
def test_deleting_an_ended_job_removes_its_files_and_rows_and_no_other_run(
    db_session: Session,
    access: ProjectAccess,
    results_dir: Path,
    status: JobStatus,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    other = ended_job(db_session, access)
    job = ended_job(db_session, access, status)

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)
    assert is_stored(db_session, other.id)
    assert [path.name for path in results_dir.iterdir()] == [f"job_{other.id}"]
    assert len(list(service.run_directory(other.id).iterdir())) == 3
    fields = f"project {access.project_id}, type record, attempt 1"
    assert f"Job {job.id} deleted by user {access.user.id}: {fields}" in caplog.text


def test_a_resumed_job_is_deleted_with_all_its_attempts(
    db_session: Session, access: ProjectAccess
) -> None:
    job = ended_job(db_session, access, JobStatus.FAILED)
    runner.resume(db_session, access, job.id)
    set_state(db_session, job, JobStatus.SUCCEEDED)

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)


def test_a_job_that_never_wrote_results_is_deleted(
    db_session: Session, access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.FAILED)

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)


@pytest.mark.parametrize(
    "status", [JobStatus.QUEUED, JobStatus.RUNNING, JobStatus.INTERRUPTED, JobStatus.STOPPED]
)
def test_a_job_that_is_active_or_can_be_resumed_is_not_deleted(
    db_session: Session, access: ProjectAccess, status: JobStatus
) -> None:
    job = ended_job(db_session, access, status)

    with pytest.raises(JobNotDeletableError):
        service.delete_job(db_session, access, job.id)

    db_session.rollback()
    assert is_stored(db_session, job.id)
    assert len(list(service.run_directory(job.id).iterdir())) == 3


def test_a_cancelled_job_is_deleted_only_once_its_worker_has_exited(
    db_session: Session, access: ProjectAccess, results_dir: Path
) -> None:
    job = enqueue(db_session, access, "write_batches")

    def cancel_then_delete(_: int) -> None:
        service.cancel_job(db_session, access, job.id)
        with pytest.raises(JobStillStoppingError) as raised:
            service.delete_job(db_session, access, job.id)
        assert (raised.value.status_code, raised.value.code) == (409, "job_still_stopping")
        assert "delet" in raised.value.message

    handlers.during_batch = cancel_then_delete
    run_job(job.id, 1)
    # The batch was saved after the refused delete, so an earlier one would have orphaned it.
    assert (service.run_directory(job.id) / "part-00000.parquet").exists()

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)
    assert list(results_dir.iterdir()) == []


@pytest.mark.parametrize("end", [service.cancel_job, service.stop_job])
def test_the_worker_s_exit_is_recorded_when_its_last_batch_fails_after_the_run_ended(
    db_session: Session,
    access: ProjectAccess,
    end: Callable[[Session, ProjectAccess, int], object],
) -> None:
    job = enqueue(db_session, access, "write_batches")

    def end_then_fail(_: int) -> None:
        end(db_session, access, job.id)
        raise RuntimeError("the provider went away")

    handlers.during_batch = end_then_fail
    run_job(job.id, 1)

    db_session.refresh(job)
    assert (job.error_code, job.heartbeat_at) == (None, None)


def test_a_cancelled_job_whose_worker_died_is_deleted_after_the_stale_time(
    db_session: Session, access: ProjectAccess
) -> None:
    job = set_state(
        db_session,
        enqueue(db_session, access),
        JobStatus.CANCELLED,
        heartbeat_at=db_now(db_session) - timedelta(minutes=16),
    )

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)


def test_a_job_cancelled_in_the_queue_after_a_resume_is_deleted_at_once(
    db_session: Session, access: ProjectAccess
) -> None:
    job = set_state(
        db_session,
        enqueue(db_session, access),
        JobStatus.FAILED,
        heartbeat_at=db_now(db_session),
    )
    runner.resume(db_session, access, job.id)
    service.cancel_job(db_session, access, job.id)

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)
    # Its entry is still on the queue; a worker that reaches it writes nothing.
    run_job(job.id, 2)
    assert handlers.received == []


def test_a_removal_that_fails_midway_keeps_the_job_and_can_be_retried(
    db_session: Session,
    access: ProjectAccess,
    results_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job = ended_job(db_session, access)

    def remove_one_file(path: Path) -> None:
        next(path.iterdir()).unlink()
        raise PermissionError("the disk refused")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "rmtree", remove_one_file)
        with pytest.raises(PermissionError):
            service.delete_job(db_session, access, job.id)
    db_session.rollback()

    assert is_stored(db_session, job.id)
    # No reader finds the results that are left.
    assert not service.run_directory(job.id).exists()

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)
    assert list(results_dir.iterdir()) == []


def test_a_run_resumed_after_a_failed_removal_is_deleted_with_what_was_left(
    db_session: Session, access: ProjectAccess, results_dir: Path
) -> None:
    job = ended_job(db_session, access)
    service.run_directory(job.id).rename(results_dir / f"job_{job.id}.deleting")
    write_results(job)

    service.delete_job(db_session, access, job.id)

    assert list(results_dir.iterdir()) == []


def test_a_database_failure_after_the_files_are_gone_can_be_retried(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = ended_job(db_session, access)

    def fail(_dao: JobDAO, _job: Job) -> None:
        raise RuntimeError("the database went away")

    with monkeypatch.context() as patch:
        patch.setattr(JobDAO, "delete", fail)
        with pytest.raises(RuntimeError):
            service.delete_job(db_session, access, job.id)
    db_session.rollback()
    assert is_stored(db_session, job.id)

    service.delete_job(db_session, access, job.id)

    assert not is_stored(db_session, job.id)


def test_the_owner_deletes_a_run_once_and_the_second_time_is_a_404(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = ended_job(db_session, access)
    log_in(client, OWNER_EMAIL)
    url = job_url(project, job.id)

    assert client.get(url).json()["can_delete"] is True
    assert client.delete(url).status_code == 204

    repeated = client.delete(url)
    assert (repeated.status_code, repeated.json()["code"]) == (404, "job_not_found")
    assert client.get(url).status_code == 404


def test_an_active_run_is_refused_with_what_can_be_deleted(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = running_job(db_session, access)
    log_in(client, OWNER_EMAIL)

    response = client.delete(job_url(project, job.id))

    assert response.status_code == 409
    assert response.json() == {
        "code": "job_not_deletable",
        "message": "Only a run that finished, failed or was cancelled can be deleted.",
        "details": None,
    }
    assert client.get(job_url(project, job.id)).json()["can_delete"] is False


def test_an_admin_who_is_not_a_member_deletes_a_run(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = ended_job(db_session, access)
    make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    log_in(client, "admin@lab.example")

    assert client.get(job_url(project, job.id)).json()["can_delete"] is True
    assert client.delete(job_url(project, job.id)).status_code == 204


def test_a_member_deletes_only_the_runs_they_started(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    member = make_user(db_session, email=MEMBER_EMAIL)
    add_to_project(db_session, project, member)
    own = ended_job(
        db_session,
        ProjectAccess(project_id=project.id, user=member, role=ProjectRole.MEMBER),
    )
    owners = ended_job(db_session, access)
    log_in(client, MEMBER_EMAIL)

    assert client.get(job_url(project, own.id)).json()["can_delete"] is True
    assert client.delete(job_url(project, own.id)).status_code == 204

    assert client.get(job_url(project, owners.id)).json()["can_delete"] is False
    refused = client.delete(job_url(project, owners.id))
    assert refused.status_code == 403
    assert refused.json()["code"] == "job_delete_forbidden"
    assert is_stored(db_session, owners.id)
    assert service.run_directory(owners.id).exists()


def test_a_run_is_not_deleted_by_a_non_member_or_under_another_project_s_path(
    client: TestClient,
    db_session: Session,
    owner: User,
    project: Project,
    access: ProjectAccess,
) -> None:
    job = ended_job(db_session, access)
    other_project = projects_service.create_project(db_session, owner, "Other")
    make_user(db_session, email="outsider@lab.example")

    log_in(client, "outsider@lab.example")
    assert client.delete(job_url(project, job.id)).status_code == 403
    log_in(client, OWNER_EMAIL)
    assert client.delete(job_url(other_project, job.id)).status_code == 404

    assert is_stored(db_session, job.id)
    assert service.run_directory(job.id).exists()


@pytest.fixture
def committed_failed_job(
    migrated_engine: Engine, fast_password_hashing: None
) -> Iterator[tuple[ProjectAccess, int]]:
    """A failed job that a second connection sees; removed after the test."""
    with Session(migrated_engine, expire_on_commit=False) as session:
        user = make_user(session, email="delete-lock@lab.example")
        project = projects_service.create_project(session, user, "Delete lock test")
        access = ProjectAccess(project_id=project.id, user=user, role=ProjectRole.OWNER)
        job = service.create_job(session, access, "record", PARAMS_JSON, title=TITLE)
        set_state(session, job, JobStatus.FAILED)
    try:
        yield access, job.id
    finally:
        with Session(migrated_engine) as session:
            session.execute(delete(JobAttempt).where(JobAttempt.job_id == job.id))
            session.execute(delete(Job).where(Job.id == job.id))
            session.execute(delete(ProjectMember).where(ProjectMember.project_id == project.id))
            session.execute(delete(Project).where(Project.id == project.id))
            session.execute(delete(User).where(User.id == user.id))
            session.commit()


@pytest.mark.parametrize(
    ("second_request", "error"),
    [(service.resume_job, JobNotResumableError), (service.delete_job, JobNotFoundError)],
)
def test_a_resume_or_a_second_delete_waits_and_then_finds_no_job(
    migrated_engine: Engine,
    committed_failed_job: tuple[ProjectAccess, int],
    second_request: Callable[[Session, ProjectAccess, int], object],
    error: type[Exception],
) -> None:
    access, job_id = committed_failed_job

    def request_in_own_session() -> None:
        with Session(migrated_engine) as session:
            second_request(session, access, job_id)

    # The executor is exited last, so a failure closes the first session, releasing the
    # lock, before waiting for the second request's thread.
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        Session(migrated_engine, expire_on_commit=False) as first_request,
    ):
        # The first request holds the lock, as if it had just taken it in delete_job.
        JobDAO(first_request).lock_in_project(access.project_id, job_id)
        second = executor.submit(request_in_own_session)
        wait_until_a_connection_waits_for_a_lock(migrated_engine)

        service.delete_job(first_request, access, job_id)

        with pytest.raises(error):
            second.result(timeout=LOCK_WAIT_TIMEOUT_SECONDS)
        assert not is_stored(first_request, job_id)
