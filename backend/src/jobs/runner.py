import logging

from pydantic import BaseModel
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.clients.redis import get_queue
from src.datasets import service as datasets_service
from src.jobs import service
from src.jobs.constants import JOB_TYPES, JobStatus, JobTypeConfig
from src.jobs.exceptions import QueueUnavailableError
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects.types import ProjectAccess
from src.shared.analysis import AnalysisParams, with_sample_seed
from src.shared.exceptions import PopulationWithoutAuthorsError, SelectionWithoutPostsError

logger = logging.getLogger(__name__)


def enqueue(
    session: Session, access: ProjectAccess, job_type: str, params: BaseModel, *, title: str
) -> Job:
    """Record a job as queued and put it on its type's queue, for a worker to run.

    An analysis that samples authors gets its sample_seed here, so every attempt draws the
    same authors. An analysis that chooses populations or filters posts is checked here, so
    every module refuses a selection with nothing to read before anything is recorded.
    ``title`` is how a researcher recognizes the run, at most ``JOB_TITLE_MAX_LENGTH``
    characters.

    Commits the session, so anything the caller added before is committed with the job.

    Raises:
        ValueError: ``job_type`` is not in ``JOB_TYPES``, a programming error.
        DatasetNotFoundError: the analysis chooses populations or filters posts of a dataset
            that is not in the project.
        FilterColumnNotMappedError: a filter reads a column the dataset did not map.
        SelectionWithoutPostsError, PopulationWithoutAuthorsError: the filters keep no post,
            or a chosen population has no author with a post they keep.
        FeatureDisabledError, FeatureNotReadyError: the job type's feature is off or not
            ready; nothing is recorded.
        ActiveJobLimitError: the user already has the most active jobs allowed. Nothing
            is committed or queued, and the user's row stays locked until the caller's
            transaction ends, as it does when the request's session closes.
        QueueUnavailableError: Redis could not be reached; the job is recorded as failed,
            so it does not stay queued with nothing to run it.
    """
    config = JOB_TYPES.get(job_type)
    if config is None:
        raise ValueError(f"Unknown job type {job_type!r}; add it to JOB_TYPES")
    if isinstance(params, AnalysisParams):
        params = with_sample_seed(params)
        _check_selection(session, access.project_id, params)
    # Committed before enqueueing, so a worker that picks the job up at once finds the row.
    job = service.create_job(session, access, job_type, params.model_dump(mode="json"), title=title)
    _put_on_queue(session, job, config)
    logger.info(
        "Job %s enqueued on %s: project %s, type %s, attempt %s, requested by user %s",
        job.id,
        config.queue,
        job.project_id,
        job_type,
        job.attempt,
        access.user.id,
    )
    return job


def resume(session: Session, access: ProjectAccess, job_id: int) -> tuple[Job, User]:
    """Move a job back to queued at its next attempt and put it on its type's queue again.

    Returns the job and the user who requested it.

    Raises:
        JobNotFoundError: no such job in this project.
        FeatureDisabledError, FeatureNotReadyError: the job type's feature is off or not
            ready.
        ActiveJobLimitError: the user who started the job already has the most active
            jobs allowed.
        JobStillStoppingError: the job is stopped, but its worker is still finishing a batch.
        JobNotResumableError: the job is not interrupted, failed, stopped or long queued.
        QueueUnavailableError: Redis could not be reached; the job is recorded as failed.
    """
    job, requester = service.resume_job(session, access, job_id)
    _put_on_queue(session, job, JOB_TYPES[job.type])
    return job, requester


def enqueue_system_job(session: Session, job: Job) -> None:
    """Put a committed job that belongs to no project on its type's queue.

    Raises:
        QueueUnavailableError: Redis could not be reached; the job is recorded as failed.
    """
    config = JOB_TYPES[job.type]
    _put_on_queue(session, job, config)
    logger.info("System job %s enqueued on %s: type %s", job.id, config.queue, job.type)


def _check_selection(session: Session, project_id: int, params: AnalysisParams) -> None:
    # A run of every post of every author needs no check: a dataset without a kept post is
    # refused at upload (NoPostsKeptError). A sample keeps at least one author of a population
    # with authors, so checking the populations in full covers samples too.
    if params.post_filters is None and params.populations is None:
        return
    populations = (
        None if params.populations is None else [choice.population for choice in params.populations]
    )
    count = datasets_service.count_selection(
        session, project_id, params.dataset_id, params.post_filters or [], populations
    )
    # By population first: when a run chose populations, the empty one is what to fix.
    for population in count.populations:
        if population.authors == 0:
            raise PopulationWithoutAuthorsError(population.population)
    if count.posts == 0:
        raise SelectionWithoutPostsError()


def _put_on_queue(session: Session, job: Job, config: JobTypeConfig) -> None:
    """Enqueue ``run_job`` for the job's current attempt; mark the job failed if Redis is down."""
    try:
        get_queue(config.queue).enqueue(
            run_job, job.id, job.attempt, job_timeout=config.timeout_seconds
        )
    except RedisError as exc:
        logger.exception("Could not enqueue job %s", job.id)
        service.mark_failed(
            session,
            job.id,
            job.attempt,
            JobStatus.QUEUED,
            QueueUnavailableError.code,
            QueueUnavailableError.MESSAGE,
        )
        raise QueueUnavailableError() from exc
