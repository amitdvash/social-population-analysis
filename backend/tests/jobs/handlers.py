"""Job handlers for tests; the ``job_types`` fixture registers them by import path."""

import threading
from collections.abc import Callable

import pyarrow as pa
from rq.timeouts import JobTimeoutException
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.exceptions import AppError, RunStoppingError
from src.jobs.models import Job
from src.jobs.types import JobContext, LLMChoice, ResumeOption
from src.shared.pipeline import run_pipeline
from src.shared.result_store import ParquetResultStore
from src.shared.types import Batch, BatchResult, RunMetadata

# Every context record_context was called with; the job_types fixture empties it.
received: list[JobContext] = []

# Set by a test once the heartbeat thread has written; the job_types fixture replaces it.
heartbeat_written = threading.Event()

# Called by report_twice between its two reports, as if during a batch; the job_types
# fixture clears it.
between_reports: Callable[[], None] | None = None

# Batch indexes write_batches processed, across runs; the job_types fixture empties it.
processed_batches: list[int] = []
# Called by write_batches while it processes a batch, with its index; the job_types fixture
# clears it.
during_batch: Callable[[int], None] | None = None
# write_batches crashes on this batch if set; the job_types fixture clears it.
crash_at_batch: int | None = None
BATCH_COUNT = 3
BATCHES_METADATA = RunMetadata(
    dataset_id="dataset-7", batch_unit="POST", batch_size=1, processor_id="test-v1"
)

# What list_options returns, as an analysis module's own list would be, apart from is_current; the
# job_types fixture empties it.
options: list[ResumeOption] = []

INTERNAL_DETAIL = "connection to /srv/secret/path refused"


class InvalidPromptError(AppError):
    status_code = 400
    code = "invalid_prompt"


class QuotaUsedUpError(RunStoppingError):
    code = "test_quota_used_up"


def record_context(context: JobContext) -> None:
    received.append(context)


def describe_questions(job: Job) -> list[tuple[str, str]]:
    return [("Questions", ", ".join(job.params["questions"]))]


def report_progress(context: JobContext) -> None:
    context.report_progress(1, None)
    context.report_progress(2, 5)


def report_twice(context: JobContext) -> None:
    context.report_progress(1, 2)
    if between_reports is not None:
        between_reports()
    context.report_progress(2, 2)
    received.append(context)


def raise_app_error(context: JobContext) -> None:
    raise InvalidPromptError("The prompt has no questions.")


def run_out_of_quota(context: JobContext) -> None:
    """Save one batch's progress, then need a person, as when a provider's quota ends."""
    context.report_progress(1, 2)
    if between_reports is not None:
        between_reports()
    raise QuotaUsedUpError("Your account reached its limit.")


def list_options(
    session: Session, user: User, job: Job, current: LLMChoice | None
) -> list[ResumeOption]:
    return [
        option.model_copy(
            update={
                "is_current": current == LLMChoice(provider=option.provider, model=option.model)
            }
        )
        for option in options
    ]


def crash(context: JobContext) -> None:
    raise RuntimeError(INTERNAL_DETAIL)


def time_out(context: JobContext) -> None:
    # What RQ raises inside the job when job_timeout passes.
    raise JobTimeoutException("Task exceeded maximum timeout value (60 seconds)")


def wait_for_heartbeat(context: JobContext) -> None:
    """Report progress once the heartbeat thread has written, as after a batch."""
    if not heartbeat_written.wait(timeout=10):
        raise AssertionError("The heartbeat thread never wrote.")
    context.report_progress(1, None)
    received.append(context)


def write_batches(context: JobContext) -> None:
    """Write BATCH_COUNT one-row batches through run_pipeline as a real handler would."""

    def process(batch: Batch) -> BatchResult:
        if batch.index == crash_at_batch:
            raise RuntimeError(INTERNAL_DETAIL)
        if during_batch is not None:
            during_batch(batch.index)
        processed_batches.append(batch.index)
        return BatchResult(index=batch.index, table=batch.table)

    batches = (Batch(index=i, table=pa.table({"post_id": [str(i)]})) for i in range(BATCH_COUNT))
    store = ParquetResultStore(context.run_dir, BATCHES_METADATA)
    run_pipeline(
        batches,
        process,
        store,
        lambda done: context.report_progress(done, BATCH_COUNT),
        lambda done: context.report_progress(done, BATCH_COUNT, starts_new_batches=True),
    )
