"""The history of a job's attempts, and progress and times that survive a resume (#236)."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import settings
from src.jobs import runner, service
from src.jobs.constants import JobStatus
from src.jobs.exceptions import QueueUnavailableError
from src.jobs.models import Job, JobAttempt
from src.jobs.tasks import run_job
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import OWNER_EMAIL, log_in, make_user
from tests.jobs import handlers
from tests.jobs.helpers import db_now, enqueue, set_state

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")

ERROR = ("internal_error", "The job failed unexpectedly.")


def attempts_of(session: Session, job: Job) -> list[JobAttempt]:
    return list(
        session.scalars(
            select(JobAttempt)
            .where(JobAttempt.job_id == job.id)
            .order_by(JobAttempt.attempt)
            .execution_options(populate_existing=True)
        )
    )


def hours_ago(session: Session, hours: float) -> datetime:
    return db_now(session) - timedelta(hours=hours)


def started_job(session: Session, access: ProjectAccess, hours: float = 2) -> Job:
    """A job whose first attempt was queued and started this long ago and still runs."""
    job = enqueue(session, access)
    service.mark_running(session, job.id, 1)
    session.refresh(job)
    [attempt] = attempts_of(session, job)
    job.queued_at = job.started_at = hours_ago(session, hours)
    attempt.queued_at = attempt.started_at = hours_ago(session, hours)
    session.commit()
    return job


@pytest.mark.parametrize(
    ("end", "outcome"),
    [
        (lambda s, access, job: service.mark_succeeded(s, job.id, 1), JobStatus.SUCCEEDED),
        (
            lambda s, access, job: service.mark_failed(s, job.id, 1, JobStatus.RUNNING, *ERROR),
            JobStatus.FAILED,
        ),
        (lambda s, access, job: service.stop_job(s, access, job.id), JobStatus.STOPPED),
        (lambda s, access, job: service.cancel_job(s, access, job.id), JobStatus.CANCELLED),
    ],
)
def test_a_running_attempt_ends_with_its_job(
    db_session: Session,
    access: ProjectAccess,
    end: Callable[[Session, ProjectAccess, Job], object],
    outcome: JobStatus,
) -> None:
    job = started_job(db_session, access)

    end(db_session, access, job)

    db_session.refresh(job)
    [attempt] = attempts_of(db_session, job)
    started_at = hours_ago(db_session, 2)
    assert (attempt.queued_at, attempt.started_at) == (started_at, started_at)
    assert (attempt.outcome, attempt.ended_at) == (outcome, job.finished_at)


def test_interrupted_attempts_end_at_their_last_heartbeat(
    db_session: Session, access: ProjectAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_active_jobs_per_user", 5)
    jobs = [started_job(db_session, access), started_job(db_session, access)]
    running = started_job(db_session, access)
    for job, hours in zip(jobs, (1.0, 0.5), strict=True):
        set_state(db_session, job, JobStatus.RUNNING, heartbeat_at=hours_ago(db_session, hours))

    service.interrupt_stale_jobs(db_session)

    ended = [attempts_of(db_session, job)[0] for job in jobs]
    assert [(attempt.outcome, attempt.ended_at) for attempt in ended] == [
        (JobStatus.INTERRUPTED, hours_ago(db_session, 1)),
        (JobStatus.INTERRUPTED, hours_ago(db_session, 0.5)),
    ]
    assert attempts_of(db_session, running)[0].outcome is None


def test_starting_another_job_ends_the_attempt_it_finds_interrupted(
    db_session: Session, access: ProjectAccess
) -> None:
    stale = started_job(db_session, access)
    set_state(db_session, stale, JobStatus.RUNNING, heartbeat_at=hours_ago(db_session, 1))

    enqueue(db_session, access)

    [attempt] = attempts_of(db_session, stale)
    assert (attempt.outcome, attempt.ended_at) == (
        JobStatus.INTERRUPTED,
        hours_ago(db_session, 1),
    )


def test_an_attempt_that_never_reached_the_queue_is_recorded_as_failed(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    redis_server.connected = False

    with pytest.raises(QueueUnavailableError):
        enqueue(db_session, access)

    [attempt] = db_session.scalars(select(JobAttempt)).all()
    assert (attempt.outcome, attempt.started_at) == (JobStatus.FAILED, None)
    assert attempt.ended_at == db_now(db_session)


def test_resuming_a_long_queued_job_ends_the_attempt_that_never_ran(
    db_session: Session, access: ProjectAccess
) -> None:
    job = enqueue(db_session, access)
    set_state(db_session, job, JobStatus.QUEUED, queued_at=hours_ago(db_session, 2))

    runner.resume(db_session, access, job.id)

    first, second = attempts_of(db_session, job)
    assert (first.outcome, first.started_at, first.ended_at) == (
        JobStatus.INTERRUPTED,
        None,
        db_now(db_session),
    )
    assert (second.outcome, second.queued_at) == (None, db_now(db_session))


def test_each_attempt_records_who_started_or_resumed_it_and_tells_the_handler(
    db_session: Session, access: ProjectAccess
) -> None:
    resumer = make_user(db_session, email="resumer@lab.example")
    job = enqueue(db_session, access)
    run_job(job.id, 1)
    set_state(db_session, job, JobStatus.FAILED)

    runner.resume(db_session, access.model_copy(update={"user": resumer}), job.id)
    run_job(job.id, 2)

    users = [access.user.id, resumer.id]
    assert [attempt.requested_by for attempt in attempts_of(db_session, job)] == users
    assert [context.requested_by for context in handlers.received] == users
    db_session.refresh(job)
    assert job.requested_by == access.user.id


def test_an_attempt_from_before_its_user_was_recorded_belongs_to_the_jobs_requester(
    db_session: Session, access: ProjectAccess
) -> None:
    job = enqueue(db_session, access)
    [attempt] = attempts_of(db_session, job)
    attempt.requested_by = None
    db_session.commit()

    run_job(job.id, 1)

    [context] = handlers.received
    assert context.requested_by == access.user.id


def test_a_system_job_has_attempts_too(db_session: Session) -> None:
    job = service.create_system_job(db_session, "progress")
    db_session.commit()

    run_job(job.id, 1)

    [attempt] = attempts_of(db_session, job)
    assert (attempt.outcome, attempt.started_at) == (JobStatus.SUCCEEDED, db_now(db_session))


def test_a_resume_keeps_the_first_start_and_records_its_own(
    db_session: Session, access: ProjectAccess
) -> None:
    job = started_job(db_session, access)
    service.record_progress(db_session, job.id, 1, 4, 10)
    service.mark_failed(db_session, job.id, 1, JobStatus.RUNNING, *ERROR)

    runner.resume(db_session, access, job.id)
    service.mark_running(db_session, job.id, 2)

    db_session.refresh(job)
    first, second = attempts_of(db_session, job)
    assert job.started_at == first.started_at == hours_ago(db_session, 2)
    assert (second.started_at, job.progress_done) == (db_now(db_session), 4)


def test_a_worker_of_an_older_attempt_changes_neither_the_job_nor_its_attempts(
    db_session: Session, access: ProjectAccess
) -> None:
    job = started_job(db_session, access)
    set_state(db_session, job, JobStatus.RUNNING, heartbeat_at=hours_ago(db_session, 1))
    runner.resume(db_session, access, job.id)
    service.mark_running(db_session, job.id, 2)

    assert service.mark_running(db_session, job.id, 1) is None
    assert service.record_progress(db_session, job.id, 1, 9, 10) is False
    service.mark_succeeded(db_session, job.id, 1)
    service.mark_failed(db_session, job.id, 1, JobStatus.RUNNING, *ERROR)

    db_session.refresh(job)
    assert (job.status, job.attempt, job.progress_done) == (JobStatus.RUNNING, 2, 0)
    first, second = attempts_of(db_session, job)
    assert (first.outcome, first.ended_at) == (JobStatus.INTERRUPTED, hours_ago(db_session, 1))
    assert (second.outcome, second.ended_at) == (None, None)


def test_progress_stays_while_a_resumed_run_skips_its_saved_batches(
    db_session: Session, access: ProjectAccess, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(handlers, "crash_at_batch", 2)
    job = enqueue(db_session, access, "write_batches")
    run_job(job.id, 1)
    monkeypatch.setattr(handlers, "crash_at_batch", None)
    runner.resume(db_session, access, job.id)
    reported: list[tuple[int, int]] = []
    record = service.record_progress

    def record_and_read(
        session: Session,
        job_id: int,
        attempt: int,
        done: int,
        total: int | None,
        *,
        starts_new_batches: bool = False,
    ) -> bool:
        is_running = record(
            session, job_id, attempt, done, total, starts_new_batches=starts_new_batches
        )
        db_session.refresh(job)
        reported.append((done, job.progress_done))
        return is_running

    monkeypatch.setattr(service, "record_progress", record_and_read)

    run_job(job.id, 2)

    # The skipped batches are still reported, since that call also stops an old worker.
    # The second (2, 2) is the start of the first new batch.
    assert reported == [(1, 2), (2, 2), (2, 2), (3, 3)]
    assert handlers.processed_batches == [0, 1, 2]


def get_job(client: TestClient, project: Project, job: Job) -> dict[str, object]:
    log_in(client, OWNER_EMAIL)
    response = client.get(f"/api/projects/{project.id}/jobs/{job.id}")
    assert response.status_code == 200
    body: dict[str, object] = response.json()
    return body


def test_the_api_adds_up_the_attempts_without_the_gaps_between_them(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = started_job(db_session, access, hours=5)
    service.stop_job(db_session, access, job.id)
    service.record_stopped_worker_exit(db_session, job.id, 1)
    [first] = attempts_of(db_session, job)
    first.ended_at = hours_ago(db_session, 4)
    db_session.commit()
    runner.resume(db_session, access, job.id)
    service.mark_running(db_session, job.id, 2)
    _, second = attempts_of(db_session, job)
    second.started_at = hours_ago(db_session, 0.5)
    db_session.commit()

    body = get_job(client, project, job)

    attempts = body["attempts"]
    assert isinstance(attempts, list)
    assert [(a["attempt"], a["outcome"], a["running_seconds"]) for a in attempts] == [
        (1, "stopped", 3600),
        (2, None, 1800),
    ]
    assert body["running_seconds"] == 5400
    assert body["started_at"] == attempts[0]["started_at"]


@pytest.mark.parametrize(
    ("status", "finished_hours_ago", "ended_hours_ago"),
    [(JobStatus.SUCCEEDED, 1.0, 1.0), (JobStatus.INTERRUPTED, None, 1.5)],
)
def test_a_job_the_previous_version_ended_during_the_deploy_stops_counting(
    client: TestClient,
    db_session: Session,
    project: Project,
    access: ProjectAccess,
    status: JobStatus,
    finished_hours_ago: float | None,
    ended_hours_ago: float,
) -> None:
    # The old worker wrote only the job, both when the attempt started and when it ended.
    job = started_job(db_session, access)
    [attempt] = attempts_of(db_session, job)
    attempt.started_at = None
    finished_at = None if finished_hours_ago is None else hours_ago(db_session, finished_hours_ago)
    set_state(
        db_session,
        job,
        status,
        finished_at=finished_at,
        heartbeat_at=hours_ago(db_session, 1.5),
    )

    body = get_job(client, project, job)

    assert body["running_seconds"] == (2 - ended_hours_ago) * 3600
    [attempt] = attempts_of(db_session, job)
    assert (attempt.outcome, attempt.ended_at) == (status, hours_ago(db_session, ended_hours_ago))


@pytest.mark.parametrize(
    ("end", "outcome"), [(service.stop_job, "stopped"), (service.cancel_job, "cancelled")]
)
def test_an_attempt_that_ends_in_the_queue_after_a_resume_never_started(
    client: TestClient,
    db_session: Session,
    project: Project,
    access: ProjectAccess,
    end: Callable[[Session, ProjectAccess, int], object],
    outcome: str,
) -> None:
    job = started_job(db_session, access)
    service.stop_job(db_session, access, job.id)
    service.record_stopped_worker_exit(db_session, job.id, 1)
    runner.resume(db_session, access, job.id)

    end(db_session, access, job.id)

    body = get_job(client, project, job)
    attempts = body["attempts"]
    assert isinstance(attempts, list)
    assert [(a["outcome"], a["running_seconds"]) for a in attempts] == [
        ("stopped", 7200),
        (outcome, 0),
    ]
    assert attempts[1]["started_at"] is None
    assert body["running_seconds"] == 7200


@pytest.mark.parametrize("stored", [0, 1, 2])
def test_a_resumed_attempt_s_own_batches_begin_after_every_saved_one(
    db_session: Session,
    access: ProjectAccess,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stored: int,
) -> None:
    """Two batches are saved, and the stored progress may be behind them.

    It is behind by one when a run stops between saving a batch and counting it, and by many
    when an older version was still skipping batches.
    """
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(handlers, "crash_at_batch", 2)
    job = enqueue(db_session, access, "write_batches")
    run_job(job.id, 1)
    db_session.refresh(job)
    set_state(db_session, job, JobStatus.FAILED, progress_done=stored)
    monkeypatch.setattr(handlers, "crash_at_batch", None)
    runner.resume(db_session, access, job.id)
    during: list[tuple[int, int, int | None, datetime | None]] = []

    def record_state(index: int) -> None:
        db_session.refresh(job)
        attempt = attempts_of(db_session, job)[1]
        during.append((index, job.progress_done, attempt.batches_at_start, attempt.first_batch_at))

    monkeypatch.setattr(handlers, "during_batch", record_state)

    run_job(job.id, 2)

    # No batch of its own is done while the first one runs, so there is no time left yet.
    assert during == [(2, 2, 2, db_now(db_session))]
    db_session.refresh(job)
    assert (job.progress_done, attempts_of(db_session, job)[1].batches_at_start) == (3, 2)


def test_where_the_new_batches_begin_is_unknown_while_saved_ones_are_skipped(
    db_session: Session, access: ProjectAccess
) -> None:
    job = started_job(db_session, access)

    service.record_progress(db_session, job.id, 1, 5, 10)

    [attempt] = attempts_of(db_session, job)
    assert (attempt.batches_at_start, attempt.first_batch_at) == (None, None)


def test_the_first_attempt_s_batches_begin_at_zero(
    db_session: Session, access: ProjectAccess, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    job = enqueue(db_session, access, "write_batches")

    run_job(job.id, 1)

    [attempt] = attempts_of(db_session, job)
    assert (attempt.batches_at_start, attempt.first_batch_at) == (0, db_now(db_session))


def test_the_api_times_the_new_batches_apart_from_the_skipping(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = started_job(db_session, access, hours=1)
    service.record_progress(db_session, job.id, 1, 30, 40, starts_new_batches=True)
    [attempt] = attempts_of(db_session, job)
    attempt.first_batch_at = hours_ago(db_session, 0.25)
    db_session.commit()

    body = get_job(client, project, job)

    attempts = body["attempts"]
    assert isinstance(attempts, list)
    assert (attempts[0]["batches_at_start"], attempts[0]["processing_seconds"]) == (30, 900)
    assert body["running_seconds"] == 3600


def test_a_worker_of_an_older_attempt_cannot_mark_where_new_batches_begin(
    db_session: Session, access: ProjectAccess
) -> None:
    job = started_job(db_session, access)
    set_state(db_session, job, JobStatus.RUNNING, heartbeat_at=hours_ago(db_session, 1))
    runner.resume(db_session, access, job.id)
    service.mark_running(db_session, job.id, 2)

    is_running = service.record_progress(db_session, job.id, 1, 3, 10, starts_new_batches=True)

    assert is_running is False
    assert [attempt.first_batch_at for attempt in attempts_of(db_session, job)] == [None, None]
