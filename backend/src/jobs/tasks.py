import logging
import threading
import time
from collections.abc import Callable
from typing import Self

from rq.timeouts import JobTimeoutException

from src.clients.postgres import SessionLocal
from src.db_models import import_all_models
from src.exceptions import AppError, RunStoppingError
from src.jobs import service
from src.jobs.constants import (
    HEARTBEAT_INTERVAL,
    JOB_TYPES,
    STOP_WITHOUT_HEARTBEAT_AFTER,
    JobStatus,
)
from src.jobs.exceptions import JobStoppedError, JobSupersededError
from src.jobs.types import JobContext, SystemJobContext
from src.logging_setup import configure_logging
from src.shared.imports import load_function

logger = logging.getLogger(__name__)

UNEXPECTED_ERROR = ("internal_error", "The job failed unexpectedly.")
TIMEOUT_ERROR = ("job_timeout", "The job took longer than its time limit.")


def run_job(job_id: int, attempt: int) -> None:
    """Run one attempt of a job; the function every RQ worker is given.

    Never raises for a handler error: the jobs table records the outcome, not RQ's
    failed-job registry.
    """
    # The worker is started by the rq CLI, which configures only RQ's own logger.
    configure_logging()
    # The worker imports only what its handlers use, and SQLAlchemy needs every table a
    # foreign key names before a handler inserts a row. Cached after the first job.
    import_all_models()
    with SessionLocal() as session:
        # Here, not in a custom RQ worker: a crash is caught when the next run starts.
        service.interrupt_stale_jobs(session)
        job = service.mark_running(session, job_id, attempt)
        if job is None:
            logger.info("Job %s attempt %s was not queued; nothing to run", job_id, attempt)
            return
        with Heartbeat(job_id, attempt) as heartbeat:

            def report_progress(
                done: int, total: int | None, *, starts_new_batches: bool = False
            ) -> None:
                heartbeat.raise_if_superseded()
                # Without this, a cancelled job would keep running until the next heartbeat.
                if service.record_progress(
                    session, job_id, attempt, done, total, starts_new_batches=starts_new_batches
                ):
                    return
                if service.record_progress_after_stop(session, job_id, attempt, done, total):
                    raise JobStoppedError()
                raise JobSupersededError(f"Job {job_id} is no longer running at attempt {attempt}")

            context: SystemJobContext
            if job.project_id is None:
                context = SystemJobContext(
                    job_id=job.id, params=job.params, report_progress=report_progress
                )
            else:
                requested_by, llm = service.attempt_inputs(session, job)
                context = JobContext(
                    job_id=job.id,
                    project_id=job.project_id,
                    requested_by=requested_by,
                    llm=llm,
                    params=job.params,
                    run_dir=service.run_directory(job.id),
                    report_progress=report_progress,
                )
            try:
                load_handler(job.type)(context)
            except (JobStoppedError, JobSupersededError):
                # No transition: the job was cancelled or stopped, or the newer attempt or the
                # stale check owns it now.
                logger.warning("Job %s attempt %s stopped before its next batch", job_id, attempt)
            except RunStoppingError as exc:
                # Expected, and for a person to fix, so without a traceback.
                logger.warning("Job %s attempt %s has to stop: %s", job_id, attempt, exc.code)
                session.rollback()
                service.mark_stopped(session, job_id, attempt, exc.code, exc.message)
            except Exception as exc:
                # The traceback goes only to the worker log; users see the safe error.
                logger.exception("Job %s raised, attempt %s", job_id, attempt)
                # The handler may have left the session's transaction failed.
                session.rollback()
                code, message = safe_error(exc)
                service.mark_failed(session, job_id, attempt, JobStatus.RUNNING, code, message)
            else:
                service.mark_succeeded(session, job_id, attempt)
        # However the handler ended: a job cancelled or stopped during its last batch, or one
        # whose batch then failed, matched no transition above.
        service.record_stopped_worker_exit(session, job_id, attempt)


class Heartbeat:
    """Writes a running job's heartbeat from a background thread while the handler runs.

    Also fences the worker (ADR 0003: one writer per run directory): ``raise_if_superseded``
    stops it once a heartbeat matched no row or none succeeded for
    ``STOP_WITHOUT_HEARTBEAT_AFTER``. The thread stops when the ``with`` block exits.
    """

    def __init__(self, job_id: int, attempt: int) -> None:
        self._job_id = job_id
        self._attempt = attempt
        # mark_running wrote the first heartbeat.
        self._last_success = time.monotonic()
        self._matched_no_row = False
        self._stopped = threading.Event()
        self._thread = threading.Thread(
            target=self._beat_until_stopped, name=f"heartbeat-job-{job_id}", daemon=True
        )

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._stopped.set()
        self._thread.join()

    def raise_if_superseded(self) -> None:
        """Raise ``JobSupersededError`` if this worker may no longer write the job's results."""
        if self._matched_no_row:
            raise JobSupersededError(
                f"Job {self._job_id} is no longer running at attempt {self._attempt}"
            )
        silence = time.monotonic() - self._last_success
        if silence > STOP_WITHOUT_HEARTBEAT_AFTER.total_seconds():
            raise JobSupersededError(f"Job {self._job_id} has had no heartbeat for {silence:.0f} s")

    def _beat_until_stopped(self) -> None:
        while not self._stopped.wait(HEARTBEAT_INTERVAL.total_seconds()):
            try:
                # A session of its own: sessions are not thread-safe.
                with SessionLocal() as session:
                    matched = service.record_heartbeat(session, self._job_id, self._attempt)
            except Exception:
                # Keep beating through a database outage; raise_if_superseded stops the
                # worker if it lasts.
                logger.exception(
                    "Heartbeat of job %s attempt %s failed", self._job_id, self._attempt
                )
                continue
            if not matched:
                self._matched_no_row = True
                return
            self._last_success = time.monotonic()


def load_handler(job_type: str) -> Callable[[SystemJobContext], None]:
    """Import the job type's handler now, so a worker loads only the modules it runs.

    A project job's handler takes the JobContext subclass, which run_job gives it.
    """
    handler: Callable[[SystemJobContext], None] = load_function(JOB_TYPES[job_type].handler)
    return handler


def safe_error(exc: Exception) -> tuple[str, str]:
    """Return the error code and message users see for an exception a handler raised."""
    if isinstance(exc, AppError):
        return exc.code, exc.message
    if isinstance(exc, JobTimeoutException):
        return TIMEOUT_ERROR
    return UNEXPECTED_ERROR
