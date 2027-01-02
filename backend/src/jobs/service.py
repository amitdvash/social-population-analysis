import json
import logging
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Literal

from pydantic import JsonValue, ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.accounts.dao import UserDAO
from src.accounts.models import User
from src.accounts.service import get_llm_key
from src.clients.llm.exceptions import LLMKeyMissingError, LLMModelUnavailableError
from src.config import settings
from src.datasets.parquet_dao import ParquetDAO
from src.datasets.service import resolve_dataset
from src.features import status as feature_status
from src.jobs.constants import (
    ACTIVE_JOB_STATUSES,
    DELETABLE_JOB_STATUSES,
    JOB_TYPES,
    JobStatus,
)
from src.jobs.dao import JobDAO
from src.jobs.exceptions import (
    ActiveJobLimitError,
    JobDeleteForbiddenError,
    JobNotCancellableError,
    JobNotDeletableError,
    JobNotFoundError,
    JobNotResumableError,
    JobNotStoppableError,
    JobNotSucceededError,
    JobStillStoppingError,
    ResumeChoiceNotSupportedError,
    ResumeModelNotAllowedError,
    ResumeProviderGoneError,
)
from src.jobs.models import Job, JobAttempt
from src.jobs.types import FinishedRun, LLMChoice, ResumeOption, TimedAttempt
from src.projects.types import ProjectAccess
from src.shared.export import ExportFormat, add_population, build_xlsx, iter_csv, iter_file
from src.shared.imports import load_function
from src.shared.result_store import StoredResults, read_run_metadata
from src.shared.types import RunMetadata, SelectionCount

logger = logging.getLogger(__name__)

RESEARCH_ESTIMATES_NOTE = (
    "The scores are research estimates of traits in text, not a diagnosis of any person."
)


def create_job(
    session: Session,
    access: ProjectAccess,
    job_type: str,
    params: dict[str, Any],
    *,
    title: str,
    llm: LLMChoice | None = None,
) -> Job:
    """Record a new job as queued, at attempt 1, and commit.

    Args:
        llm: What the first attempt asks, for a job type with an LLM.

    Raises:
        FeatureDisabledError, FeatureNotReadyError: the job type's feature is off or not
            ready.
        ActiveJobLimitError: the user already has ``max_active_jobs_per_user`` jobs queued
            or running, in any project.
    """
    feature_status.require_job_type_usable(session, job_type)
    # The count and the insert run with the user's row locked. Without the lock, two
    # requests at once could both count one job below the limit and both insert.
    UserDAO(session).get_for_update(access.user.id)
    # A job left running by a dead worker must not keep counting toward the limit.
    interrupted = JobDAO(session).interrupt_stale(access.user.id)
    _check_active_job_limit(session, access.user.id)
    job = JobDAO(session).create(
        Job(
            project_id=access.project_id,
            requested_by=access.user.id,
            type=job_type,
            params=params,
            title=title,
            status=JobStatus.QUEUED,
        ),
        llm,
    )
    session.commit()
    for stale in interrupted:
        log_transition(stale, "interrupted")
    return job


def create_system_job(session: Session, job_type: str) -> Job:
    """Record a new job that belongs to no project, as queued; the caller commits."""
    return JobDAO(session).create(Job(type=job_type, params={}, status=JobStatus.QUEUED))


def get_job(session: Session, project_id: int, job_id: int) -> tuple[Job, User]:
    """Return the job and the user who requested it, after marking stale jobs interrupted.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
    """
    interrupt_stale_jobs(session)
    return _find_job(session, project_id, job_id)


def list_attempts(session: Session, job_id: int) -> list[TimedAttempt]:
    """Return the job's attempts in order, each with how long it ran so far."""
    return JobDAO(session).list_attempts(job_id)


def describe_own_params(job: Job) -> list[tuple[str, str]] | None:
    """Return the job's own parameters in words; None if its type does not word them."""
    config = JOB_TYPES.get(job.type)
    if config is None or config.describe_params is None:
        return None
    describe: Callable[[Job], list[tuple[str, str]]] = load_function(config.describe_params)
    return describe(job)


def list_jobs(
    session: Session,
    project_id: int,
    statuses: list[JobStatus] | None,
    page: int,
    page_size: int,
    job_type: str | None = None,
) -> tuple[list[tuple[Job, User]], int]:
    """Return one page of the project's jobs with their requesters, newest first, and the total.

    Stale jobs are marked interrupted first. ``statuses`` limits the list to jobs in any of
    them, and ``job_type`` to one type; None lists every one.
    """
    interrupt_stale_jobs(session)
    return JobDAO(session).list_in_project(project_id, statuses, page, page_size, job_type)


def list_resume_options(session: Session, access: ProjectAccess, job_id: int) -> list[ResumeOption]:
    """Return what this user may resume the job with; empty if there is nothing to choose.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
        FeatureDisabledError, FeatureNotReadyError: the job type's feature is off or not
            ready.
    """
    job, _ = _find_job(session, access.project_id, job_id)
    feature_status.require_job_type_usable(session, job.type)
    return _resume_options(session, access.user, job) or []


def resume_job(
    session: Session, access: ProjectAccess, job_id: int, choice: LLMChoice | None = None
) -> tuple[Job, User]:
    """Move a job back to queued at its next attempt, commit, and return it and its requester.

    Resumable: interrupted, failed, stopped, or queued for over ``RESUMABLE_QUEUED_AFTER``
    (never put on the queue). Stale jobs are marked interrupted first, so a job whose worker
    died is resumable. The job's ``requested_by`` stays the user who started it, and the new
    attempt's is the user who resumes it.

    Args:
        choice: One of ``list_resume_options``; None keeps what the last attempt used.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
        FeatureDisabledError, FeatureNotReadyError: the job type's feature is off or not
            ready.
        ActiveJobLimitError: the user who started the job already has the most active
            jobs allowed.
        JobStillStoppingError: the job is stopped, but its worker is still finishing a batch.
        JobNotResumableError: the job is in any other state.
        ResumeChoiceNotSupportedError: the job type has nothing to choose.
        ResumeModelNotAllowedError: the choice is not one of the options.
        ResumeProviderGoneError: what the last attempt used is no longer an option.
        LLMKeyMissingError: the provider needs this user's own API key, and they saved none.
        UnreadableLlmKeyError: their saved key does not decrypt.
        LLMModelUnavailableError: the model cannot answer now.
    """
    interrupt_stale_jobs(session)
    job, requester = _find_job(session, access.project_id, job_id)
    feature_status.require_job_type_usable(session, job.type)
    if job.status in (JobStatus.RUNNING, JobStatus.SUCCEEDED, JobStatus.CANCELLED):
        raise JobNotResumableError()
    # Before the lock, since it may ask the provider whether it is ready.
    option = _choose_option(_resume_options(session, access.user, job), choice)
    if option is not None:
        _require_ready(session, access.user, option)
    # The job counts toward the user who started it, so their limit applies, under the same
    # lock as create_job. A change to the job after this read fails the attempt condition.
    UserDAO(session).get_for_update(requester.id)
    # A queued job already counts, so resuming it adds no active job.
    if job.status not in ACTIVE_JOB_STATUSES:
        _check_active_job_limit(session, requester.id)
    resumed = JobDAO(session).requeue_if_resumable(job.id, job.attempt, access.user.id, option)
    if resumed is None and job.status == JobStatus.STOPPED:
        raise JobStillStoppingError("Resume it once that batch is saved.")
    if resumed is None:
        raise JobNotResumableError()
    session.commit()
    log_transition(resumed, "resumed")
    return resumed, requester


def cancel_job(session: Session, access: ProjectAccess, job_id: int) -> tuple[Job, User]:
    """Mark a queued or running job cancelled, commit, and return it and its requester.

    Only the row changes. A queued job stays on its RQ queue, and ``mark_running`` skips it
    when a worker reaches it. A running job's worker stops at its next ``report_progress``.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
        JobNotCancellableError: the job is not queued or running.
    """
    cancelled = _end_active_job(session, access, job_id, JobStatus.CANCELLED)
    if cancelled is None:
        raise JobNotCancellableError()
    return cancelled


def stop_job(session: Session, access: ProjectAccess, job_id: int) -> tuple[Job, User]:
    """Mark a queued or running job stopped, commit, and return it and its requester.

    Like cancel, except that a stopped job can be resumed: its finished batches stay, and
    resume continues from the last one.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
        JobNotStoppableError: the job is not queued or running.
    """
    stopped = _end_active_job(session, access, job_id, JobStatus.STOPPED)
    if stopped is None:
        raise JobNotStoppableError()
    return stopped


def delete_job(session: Session, access: ProjectAccess, job_id: int) -> None:
    """Delete a finished job for good: its result files, its attempts and its row.

    The files go first, so a failure on the way leaves the row, and deleting again finishes
    the work. The job's row stays locked meanwhile: a resume waits, and then finds no job.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
        JobDeleteForbiddenError: the user is not a project owner, an admin, or the user who
            started the job.
        JobNotDeletableError: the job is queued, running, interrupted or stopped.
        JobStillStoppingError: the job is cancelled, but its worker is still finishing a batch.
    """
    jobs = JobDAO(session)
    row = jobs.lock_in_project(access.project_id, job_id)
    if row is None:
        raise JobNotFoundError()
    job, worker_has_exited = row
    if not _may_delete(access, job):
        raise JobDeleteForbiddenError()
    if job.status not in DELETABLE_JOB_STATUSES:
        raise JobNotDeletableError()
    if job.status == JobStatus.CANCELLED and not worker_has_exited:
        raise JobStillStoppingError("Try deleting it again in a few minutes.")
    _remove_run_directory(job.id)
    jobs.delete(job)
    session.commit()
    log_transition(job, f"deleted by user {access.user.id}")


def can_delete_job(access: ProjectAccess, job: Job) -> bool:
    """Return whether to offer this user to delete the job, by its status and their role.

    ``delete_job`` can still refuse a cancelled job for the minutes its worker needs to exit.
    """
    return job.status in DELETABLE_JOB_STATUSES and _may_delete(access, job)


def _may_delete(access: ProjectAccess, job: Job) -> bool:
    return access.is_owner_or_admin or job.requested_by == access.user.id


def _remove_run_directory(job_id: int) -> None:
    run_dir = run_directory(job_id)
    # Renamed first, in one step, so a removal that fails midway never leaves a run that
    # shows part of its results.
    being_deleted = run_dir.with_name(f"{run_dir.name}.deleting")
    if being_deleted.exists():
        shutil.rmtree(being_deleted)
    if run_dir.exists():
        run_dir.rename(being_deleted)
        shutil.rmtree(being_deleted)


def _end_active_job(
    session: Session,
    access: ProjectAccess,
    job_id: int,
    status: Literal[JobStatus.CANCELLED, JobStatus.STOPPED],
) -> tuple[Job, User] | None:
    """Move a queued or running job to status and commit; None if it is in another state.

    Ending only reduces work and shows no results, so it needs nothing from the job type's
    feature: an admin who turns a feature off mid-run can still stop the run.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
    """
    # A running job whose worker died is interrupted, not cancelled or stopped.
    interrupt_stale_jobs(session)
    job, requester = _find_job(session, access.project_id, job_id)
    # No attempt condition: this targets the job, and a resume between the read and this
    # update must not turn it into a 409. Status alone fences every worker.
    ended = JobDAO(session).end_if_active(job.id, status)
    if ended is None:
        return None
    session.commit()
    # Any member can end another member's run, so the log says who did.
    log_transition(ended, f"{status.value} by user {access.user.id}")
    return ended, requester


def attempt_inputs(session: Session, job: Job) -> tuple[int, LLMChoice | None]:
    """Return who started or resumed the current attempt of a project's job, and its LLM."""
    attempt = JobDAO(session).get_attempt(job)
    requester = attempt.requested_by if attempt else None
    llm = _llm_of(attempt)
    # The worker calls this before a run of hours, during which no transaction may stay open.
    session.commit()
    if requester is None:
        # An attempt from before attempts recorded their user.
        requester = job.requested_by
    assert requester is not None
    return requester, llm


def run_directory(job_id: int) -> Path:
    """Return the directory of the job's results, the same on every attempt."""
    return settings.data_dir / "results" / f"job_{job_id}"


def recorded_selection(job: Job) -> SelectionCount | None:
    """Return what the job's analysis run recorded it reads; None if it recorded nothing."""
    metadata = _recorded_metadata(job)
    return None if metadata is None else metadata.selection


def recorded_provenance(job: Job) -> dict[str, JsonValue]:
    """Return the provenance the job's analysis run recorded; empty if it recorded none."""
    metadata = _recorded_metadata(job)
    provenance = None if metadata is None else metadata.config.get("provenance")
    return provenance if isinstance(provenance, dict) else {}


def _recorded_metadata(job: Job) -> RunMetadata | None:
    """Return the metadata of the job's run; None if it has not started.

    Also None, with a warning, for an invalid metadata.json: the results pages report it, and
    it must not keep the runs list or the run page from loading.
    """
    if job.started_at is None:
        return None
    try:
        return read_run_metadata(run_directory(job.id))
    except ValidationError:
        logger.warning("Job %s has an invalid metadata.json; shown without what it says", job.id)
        return None


def find_finished_run(
    session: Session, project_id: int, job_id: int, job_type: str | None = None
) -> FinishedRun:
    """Return the project's succeeded analysis run, for reading its results.

    Args:
        job_type: The only job type to find; None finds any.

    Raises:
        JobNotFoundError: no such job, it belongs to another project, or it is of another
            type than job_type, whatever its status.
        FeatureDisabledError: the job type's feature is off.
        JobNotSucceededError: the job is in any other status.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
    """
    job, _ = get_job(session, project_id, job_id)
    if job_type is not None and job.type != job_type:
        raise JobNotFoundError()
    feature_status.require_job_type_enabled(session, job.type)
    if job.status != JobStatus.SUCCEEDED:
        raise JobNotSucceededError()
    run_dir = run_directory(job.id)
    metadata = read_run_metadata(run_dir)
    if metadata is None:
        raise FileNotFoundError(f"Job {job.id} succeeded, but {run_dir} holds no run")
    dataset_dir = resolve_dataset(session, project_id, job.params["dataset_id"])
    return FinishedRun(job=job, metadata=metadata, run_dir=run_dir, dataset_dir=dataset_dir)


def export_results(
    session: Session, project_id: int, job_id: int, export_format: ExportFormat
) -> tuple[str, Iterator[bytes]]:
    """Return the file name and the content of a finished run's results, with populations.

    The rows are the stored ones, in stored order, plus a ``population`` column. Every
    expected error is raised here, before the first byte of the content.

    Raises:
        JobNotFoundError: no such job, or it belongs to another project.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
        FeatureDisabledError: the job type's feature is off.
        NotExportableToExcelError: the results do not fit in an Excel workbook.
    """
    run = find_finished_run(session, project_id, job_id)
    # The request's session closes only after the whole response is sent. Without this, a
    # slow download would keep a pooled connection for its entire length.
    session.commit()
    populations = ParquetDAO(run.dataset_dir).read_populations()
    results = StoredResults(run.run_dir)
    schema = add_population(results.schema.empty_table(), populations).schema
    tables = (add_population(table, populations) for table in results.iter_tables())
    filename = f"job-{run.job.id}-{run.job.type}.{export_format}"
    if export_format is ExportFormat.CSV:
        return filename, iter_csv(schema, tables)
    workbook = build_xlsx(schema, tables, results.count_rows(), describe_run(run))
    return filename, iter_file(workbook)


def describe_run(run: FinishedRun) -> list[tuple[str, str]]:
    """Return the labels and values that state where a file made from this run came from."""
    analysis, _, version = run.metadata.processor_id.partition("@")
    finished_at = run.job.finished_at
    return [
        ("Analysis", analysis),
        ("Analysis version", version),
        ("Job id", str(run.job.id)),
        ("Finished at", finished_at.isoformat() if finished_at else ""),
        ("Dataset id", str(run.job.params["dataset_id"])),
        ("Dataset folder", run.metadata.dataset_id),
        ("Parameters", json.dumps(run.job.params, ensure_ascii=False)),
        ("Provenance", json.dumps(run.metadata.config.get("provenance"), ensure_ascii=False)),
        ("Note", RESEARCH_ESTIMATES_NOTE),
    ]


def interrupt_stale_jobs(session: Session) -> None:
    """Mark every running job with no heartbeat for ``STALE_AFTER`` as interrupted, and commit."""
    interrupted = JobDAO(session).interrupt_stale()
    session.commit()
    for job in interrupted:
        log_transition(job, "interrupted")


def mark_running(session: Session, job_id: int, attempt: int) -> Job | None:
    """Move a queued job to running and return it; None if it was not queued at this attempt.

    None is what a duplicate delivery from Redis gets, since the first copy already moved
    the job on.
    """
    jobs = JobDAO(session)
    job = jobs.update_if(
        job_id,
        attempt,
        JobStatus.QUEUED,
        {
            "status": JobStatus.RUNNING,
            "started_at": func.coalesce(Job.started_at, func.now()),
            # The first heartbeat, so a worker that dies before its thread writes one is caught.
            "heartbeat_at": func.now(),
        },
    )
    if job is not None:
        jobs.start_attempt(job)
    session.commit()
    if job is not None:
        log_transition(job, "started")
    return job


def mark_succeeded(session: Session, job_id: int, attempt: int) -> None:
    """Move a running job to succeeded, if it is still running at this attempt."""
    jobs = JobDAO(session)
    job = jobs.update_if(
        job_id,
        attempt,
        JobStatus.RUNNING,
        {"status": JobStatus.SUCCEEDED, "finished_at": func.now()},
    )
    if job is not None:
        jobs.end_attempts(job.id)
    session.commit()
    if job is not None:
        log_transition(job, "succeeded")


def mark_stopped(
    session: Session, job_id: int, attempt: int, error_code: str, error_message: str
) -> None:
    """Move a running job to stopped with the reason, if it is still running at this attempt.

    The worker calls it once it writes nothing more, so the job can be resumed right away.
    """
    jobs = JobDAO(session)
    job = jobs.update_if(
        job_id,
        attempt,
        JobStatus.RUNNING,
        {
            "status": JobStatus.STOPPED,
            "error_code": error_code,
            "error_message": error_message,
            "finished_at": func.now(),
            "heartbeat_at": None,
        },
    )
    if job is not None:
        jobs.end_attempts(job.id)
    session.commit()
    if job is not None:
        log_transition(job, f"stopped with {error_code}")


def mark_failed(
    session: Session,
    job_id: int,
    attempt: int,
    from_status: JobStatus,
    error_code: str,
    error_message: str,
) -> None:
    """Move a job to failed with an error safe to show users, if it is still at from_status."""
    jobs = JobDAO(session)
    job = jobs.update_if(
        job_id,
        attempt,
        from_status,
        {
            "status": JobStatus.FAILED,
            "error_code": error_code,
            "error_message": error_message,
            "finished_at": func.now(),
        },
    )
    if job is not None:
        jobs.end_attempts(job.id)
    session.commit()
    if job is not None:
        log_transition(job, f"failed with {error_code}")


def record_progress(
    session: Session,
    job_id: int,
    attempt: int,
    done: int,
    total: int | None,
    *,
    starts_new_batches: bool = False,
) -> bool:
    """Store the job's progress, in its own short transaction; False if it is no longer running.

    A resumed run also reports the batches it skips, counting from 1, so the progress keeps the
    greater number. False means the job was stopped, cancelled or interrupted, or a newer attempt
    owns it, and the worker must stop.

    Args:
        starts_new_batches: The attempt has skipped the saved batches and begins its first new
            one now.
    """
    jobs = JobDAO(session)
    job = jobs.update_if(
        job_id,
        attempt,
        JobStatus.RUNNING,
        {"progress_done": func.greatest(Job.progress_done, done), "progress_total": total},
    )
    if job is not None and starts_new_batches:
        jobs.start_new_batches(job)
    session.commit()
    return job is not None


def record_progress_after_stop(
    session: Session, job_id: int, attempt: int, done: int, total: int | None
) -> bool:
    """Store the progress of a job that a user stopped; False if it is not stopped at this attempt.

    True also tells the worker that the run directory is still its own: nothing can resume the job
    before this worker exits.
    """
    job = JobDAO(session).update_if(
        job_id,
        attempt,
        JobStatus.STOPPED,
        {"progress_done": func.greatest(Job.progress_done, done), "progress_total": total},
    )
    session.commit()
    return job is not None


def record_stopped_worker_exit(session: Session, job_id: int, attempt: int) -> None:
    """Clear the heartbeat of a job stopped or cancelled at this attempt.

    Its worker calls this once it has stopped writing to the run directory, so a stopped job
    can be resumed and a cancelled one deleted. Its heartbeat thread must have ended, or that could
    write the heartbeat again. Does nothing for a job in any other state, or at another attempt.
    """
    for status in (JobStatus.STOPPED, JobStatus.CANCELLED):
        JobDAO(session).update_if(job_id, attempt, status, {"heartbeat_at": None})
    session.commit()


def record_heartbeat(session: Session, job_id: int, attempt: int) -> bool:
    """Store that the worker is alive; False if it may no longer write at this attempt.

    A job that a user stopped still gets heartbeats: its worker is saving the batches in flight, and
    without them the job could be resumed before it has finished.
    """
    jobs = JobDAO(session)
    is_recorded = any(
        jobs.update_if(job_id, attempt, status, {"heartbeat_at": func.now()}) is not None
        for status in (JobStatus.RUNNING, JobStatus.STOPPED)
    )
    session.commit()
    return is_recorded


def log_transition(job: Job, event: str) -> None:
    logger.info(
        "Job %s %s: project %s, type %s, attempt %s",
        job.id,
        event,
        job.project_id,
        job.type,
        job.attempt,
    )


def _find_job(session: Session, project_id: int, job_id: int) -> tuple[Job, User]:
    row = JobDAO(session).get_in_project(project_id, job_id)
    if row is None:
        raise JobNotFoundError()
    return row


def _llm_of(attempt: JobAttempt | None) -> LLMChoice | None:
    if attempt is None or attempt.llm_provider is None or attempt.llm_model is None:
        return None
    return LLMChoice(provider=attempt.llm_provider, model=attempt.llm_model)


def _resume_options(session: Session, user: User, job: Job) -> list[ResumeOption] | None:
    """Return what the job's type lists for this user; None if the type has nothing to choose."""
    path = JOB_TYPES[job.type].resume_options
    if path is None:
        return None
    list_options: Callable[[Session, User, Job, LLMChoice | None], list[ResumeOption]] = (
        load_function(path)
    )
    return list_options(session, user, job, _llm_of(JobDAO(session).get_attempt(job)))


def _choose_option(
    options: list[ResumeOption] | None, choice: LLMChoice | None
) -> ResumeOption | None:
    """Return what the next attempt asks, or raise why there is none; see ``resume_job``."""
    if options is None:
        if choice is not None:
            raise ResumeChoiceNotSupportedError()
        return None
    for option in options:
        is_chosen = (
            option.is_current
            if choice is None
            else (option.provider, option.model) == (choice.provider, choice.model)
        )
        if is_chosen:
            return option
    raise ResumeProviderGoneError() if choice is None else ResumeModelNotAllowedError()


def _require_ready(session: Session, user: User, option: ResumeOption) -> None:
    """Raise why this user cannot run the option now, if they cannot; see ``resume_job``."""
    if option.unavailable_code == "missing_key":
        # Raises its own error for a saved key that does not decrypt.
        get_llm_key(session, user.id, option.provider)
        raise LLMKeyMissingError(option.provider_label)
    if option.unavailable_reason is not None:
        raise LLMModelUnavailableError(option.unavailable_reason)


def _check_active_job_limit(session: Session, user_id: int) -> None:
    if JobDAO(session).count_active_for_user(user_id) >= settings.max_active_jobs_per_user:
        raise ActiveJobLimitError(settings.max_active_jobs_per_user)
