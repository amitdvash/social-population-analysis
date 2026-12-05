import importlib
import logging
from collections.abc import Callable

from rq.timeouts import JobTimeoutException

from src.clients.postgres import SessionLocal
from src.config import settings
from src.exceptions import AppError
from src.jobs import service
from src.jobs.constants import JOB_TYPES, JobStatus
from src.jobs.types import JobContext
from src.logging_setup import configure_logging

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
    with SessionLocal() as session:
        job = service.mark_running(session, job_id, attempt)
        if job is None:
            logger.info("Job %s attempt %s was not queued; nothing to run", job_id, attempt)
            return
        context = JobContext(
            job_id=job.id,
            project_id=job.project_id,
            params=job.params,
            run_dir=settings.data_dir / "results" / f"job_{job.id}",
            report_progress=lambda done, total: service.record_progress(
                session, job_id, attempt, done, total
            ),
        )
        try:
            load_handler(job.type)(context)
        except Exception as exc:
            # The traceback goes only to the worker log; users see the safe error.
            logger.exception("Job %s raised, attempt %s", job_id, attempt)
            # The handler may have left the session's transaction failed.
            session.rollback()
            code, message = safe_error(exc)
            service.mark_failed(session, job_id, attempt, JobStatus.RUNNING, code, message)
            return
        service.mark_succeeded(session, job_id, attempt)


def load_handler(job_type: str) -> Callable[[JobContext], None]:
    """Import the job type's handler now, so a worker loads only the modules it runs."""
    module_name, _, function_name = JOB_TYPES[job_type].handler.rpartition(".")
    handler: Callable[[JobContext], None] = getattr(
        importlib.import_module(module_name), function_name
    )
    return handler


def safe_error(exc: Exception) -> tuple[str, str]:
    """Return the error code and message users see for an exception a handler raised."""
    if isinstance(exc, AppError):
        return exc.code, exc.message
    if isinstance(exc, JobTimeoutException):
        return TIMEOUT_ERROR
    return UNEXPECTED_ERROR
