"""Heartbeat, stale detection and fencing of workers that may no longer write (#67)."""

import logging
import threading
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from src.config import settings
from src.jobs import service, tasks
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects.types import ProjectAccess
from tests.jobs import handlers
from tests.jobs.helpers import db_now, enqueue

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")

HeartbeatWriter = Callable[[Session, int, int], bool]


def make_running(session: Session, job: Job, heartbeat_age: timedelta) -> Job:
    job.status = JobStatus.RUNNING
    job.heartbeat_at = db_now(session) - heartbeat_age
    session.commit()
    return job


@pytest.fixture
def heartbeat_results(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """Make the heartbeat thread beat at once, and record the result of its first write.

    Later beats return without touching the database: the test's run_job shares one
    connection with the thread, so only one of them may use it at a time.
    """
    results: list[bool] = []
    write = service.record_heartbeat

    def first_write_only(session: Session, job_id: int, attempt: int) -> bool:
        if handlers.heartbeat_written.is_set():
            return True
        results.append(write(session, job_id, attempt))
        handlers.heartbeat_written.set()
        return results[0]

    monkeypatch.setattr(tasks, "HEARTBEAT_INTERVAL", timedelta(milliseconds=10))
    monkeypatch.setattr(service, "record_heartbeat", first_write_only)
    return results


def heartbeat_threads() -> list[threading.Thread]:
    return [thread for thread in threading.enumerate() if thread.name.startswith("heartbeat-")]


def test_starting_a_job_writes_its_first_heartbeat(
    db_session: Session, access: ProjectAccess
) -> None:
    job = enqueue(db_session, access)

    service.mark_running(db_session, job.id, 1)

    db_session.refresh(job)
    assert job.heartbeat_at == db_now(db_session)


def test_record_heartbeat_updates_a_running_job_at_its_attempt(
    db_session: Session, access: ProjectAccess
) -> None:
    job = make_running(db_session, enqueue(db_session, access), timedelta(minutes=1))

    assert service.record_heartbeat(db_session, job.id, 1) is True

    db_session.refresh(job)
    assert job.heartbeat_at == db_now(db_session)


def test_a_stopped_job_gets_heartbeats_until_its_worker_exits(
    db_session: Session, access: ProjectAccess
) -> None:
    # Without them, one already 14 minutes old would allow a resume a minute after the stop.
    job = make_running(db_session, enqueue(db_session, access), timedelta(minutes=14))
    service.stop_job(db_session, access, job.id)

    assert service.record_heartbeat(db_session, job.id, 1) is True

    db_session.refresh(job)
    assert (job.status, job.heartbeat_at) == (JobStatus.STOPPED, db_now(db_session))


def test_the_heartbeat_is_cleared_only_after_its_thread_ended(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = enqueue(db_session, access)
    threads: list[list[threading.Thread]] = []
    monkeypatch.setattr(
        service, "record_stopped_worker_exit", lambda *_: threads.append(heartbeat_threads())
    )

    run_job(job.id, 1)

    assert threads == [[]]


@pytest.mark.parametrize(
    ("status", "attempt"),
    [
        (JobStatus.RUNNING, 2),
        (JobStatus.STOPPED, 2),
        (JobStatus.QUEUED, 1),
        (JobStatus.CANCELLED, 1),
        (JobStatus.INTERRUPTED, 1),
    ],
)
def test_record_heartbeat_matches_no_row_for_another_attempt_or_status(
    db_session: Session, access: ProjectAccess, status: JobStatus, attempt: int
) -> None:
    job = enqueue(db_session, access)
    job.status = status
    db_session.commit()

    assert service.record_heartbeat(db_session, job.id, attempt) is False


def test_the_heartbeat_thread_writes_while_the_handler_runs_and_stops_with_it(
    db_session: Session, access: ProjectAccess, heartbeat_results: list[bool]
) -> None:
    job = enqueue(db_session, access, "wait_for_heartbeat")

    run_job(job.id, 1)

    assert heartbeat_results == [True]
    db_session.refresh(job)
    assert job.status == JobStatus.SUCCEEDED
    assert heartbeat_threads() == []


def test_a_running_job_with_no_heartbeat_for_15_minutes_is_interrupted_when_read(
    db_session: Session, access: ProjectAccess, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    job = make_running(db_session, enqueue(db_session, access), timedelta(minutes=16))

    read, _ = service.get_job(db_session, access.project_id, job.id)

    assert read.status == JobStatus.INTERRUPTED
    fields = f"project {access.project_id}, type record, attempt 1"
    assert f"Job {job.id} interrupted: {fields}" in caplog.text


def test_a_running_job_with_a_recent_heartbeat_stays_running(
    db_session: Session, access: ProjectAccess
) -> None:
    job = make_running(db_session, enqueue(db_session, access), timedelta(minutes=14))

    read, _ = service.get_job(db_session, access.project_id, job.id)

    assert read.status == JobStatus.RUNNING


def test_a_worker_start_interrupts_stale_jobs(db_session: Session, access: ProjectAccess) -> None:
    stale = make_running(db_session, enqueue(db_session, access), timedelta(minutes=16))
    job = enqueue(db_session, access)

    run_job(job.id, 1)

    db_session.refresh(stale)
    assert stale.status == JobStatus.INTERRUPTED


def test_a_stale_job_no_longer_counts_toward_the_active_job_limit(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 1)
    stale = make_running(db_session, enqueue(db_session, access), timedelta(minutes=16))

    enqueue(db_session, access)

    db_session.refresh(stale)
    assert stale.status == JobStatus.INTERRUPTED


def test_a_worker_whose_heartbeat_matches_no_row_stops_without_a_transition(
    db_session: Session,
    access: ProjectAccess,
    heartbeat_results: list[bool],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    job = enqueue(db_session, access, "wait_for_heartbeat")
    write_after_resume = service.record_heartbeat

    def resume_then_write(session: Session, job_id: int, attempt: int) -> bool:
        # The job was marked interrupted and resumed while this worker still ran.
        session.execute(
            update(Job).where(Job.id == job_id).values(status=JobStatus.QUEUED, attempt=2)
        )
        session.commit()
        return write_after_resume(session, job_id, attempt)

    monkeypatch.setattr(service, "record_heartbeat", resume_then_write)

    run_job(job.id, 1)

    assert heartbeat_results == [False]
    # The handler stopped at report_progress, before its next batch.
    assert handlers.received == []
    db_session.refresh(job)
    assert (job.status, job.attempt, job.progress_done, job.finished_at) == (
        JobStatus.QUEUED,
        2,
        0,
        None,
    )
    assert f"Job {job.id} attempt 1 stopped before its next batch" in caplog.text
    assert heartbeat_threads() == []


def test_a_worker_with_no_heartbeat_for_5_minutes_stops_without_a_transition(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As if the last successful heartbeat were already longer ago than the limit.
    monkeypatch.setattr(tasks, "STOP_WITHOUT_HEARTBEAT_AFTER", timedelta(0))
    job = enqueue(db_session, access, "progress")

    run_job(job.id, 1)

    db_session.refresh(job)
    assert (job.status, job.progress_done, job.finished_at) == (JobStatus.RUNNING, 0, None)


def test_a_fenced_worker_stops_inside_run_pipeline_before_its_next_batch(
    db_session: Session, access: ProjectAccess, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    # The heartbeats stop during the first batch.
    handlers.during_batch = lambda index: monkeypatch.setattr(
        tasks, "STOP_WITHOUT_HEARTBEAT_AFTER", timedelta(0)
    )
    job = enqueue(db_session, access, "write_batches")

    run_job(job.id, 1)

    run_dir = tmp_path / "results" / f"job_{job.id}"
    assert sorted(path.name for path in run_dir.glob("part-*.parquet")) == ["part-00000.parquet"]
    assert handlers.processed_batches == [0]
    db_session.refresh(job)
    assert (job.status, job.finished_at) == (JobStatus.RUNNING, None)
