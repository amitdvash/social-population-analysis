"""Job handlers for tests; the ``job_types`` fixture registers them by import path."""

from rq.timeouts import JobTimeoutException

from src.exceptions import AppError
from src.jobs.types import JobContext

# Every context record_context was called with; the job_types fixture empties it.
received: list[JobContext] = []

INTERNAL_DETAIL = "connection to /srv/secret/path refused"


class InvalidPromptError(AppError):
    status_code = 400
    code = "invalid_prompt"


def record_context(context: JobContext) -> None:
    received.append(context)


def report_progress(context: JobContext) -> None:
    context.report_progress(1, None)
    context.report_progress(2, 5)


def raise_app_error(context: JobContext) -> None:
    raise InvalidPromptError("The prompt has no questions.")


def crash(context: JobContext) -> None:
    raise RuntimeError(INTERNAL_DETAIL)


def time_out(context: JobContext) -> None:
    # What RQ raises inside the job when job_timeout passes.
    raise JobTimeoutException("Task exceeded maximum timeout value (60 seconds)")
