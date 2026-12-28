"""Turning features on and off, and their setup jobs. Reading their state is in status.py."""

import logging

from sqlalchemy.orm import Session

from src.features import status
from src.features.dao import FeatureToggleDAO
from src.features.types import FeatureState
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.constants import JobStatus
from src.jobs.dao import JobDAO
from src.jobs.models import Job

logger = logging.getLogger(__name__)


def list_states(session: Session) -> list[FeatureState]:
    """Return every feature's state, after marking a setup job whose worker died interrupted."""
    jobs_service.interrupt_stale_jobs(session)
    return status.list_states(session)


def set_enabled(session: Session, key: str, enabled: bool, actor: str) -> FeatureState:
    """Turn a feature on or off, commit, and return its state.

    Turning on a feature that needs setup queues its setup job, unless one is already
    queued or running; turning it on again after a failed setup retries it. A setup job
    queued for over RESUMABLE_QUEUED_AFTER is queued again at its next attempt, so if its
    old queue entry still reaches a worker, that one does nothing. Turning a
    feature off only hides it: its data and any running setup stay.

    Args:
        actor: Who made the change, for the log.

    Raises:
        FeatureNotFoundError: no such feature.
        QueueUnavailableError: Redis could not be reached; the change is saved and logged,
            and the feature's state shows the failed setup.
    """
    feature = status.get_feature(key)
    # Before the lock: it commits, and a dead worker's job must not block a retry.
    jobs_service.interrupt_stale_jobs(session)
    # Locked, so two admins turning it on at once queue one setup job.
    toggle = FeatureToggleDAO(session).set_enabled_and_lock(key, enabled)
    setup = feature.setup
    setup_job: Job | None = None
    if enabled and setup is not None and toggle.setup_version != setup.version:
        jobs = JobDAO(session)
        latest = jobs.latest_system_job(setup.job_type)
        if latest is not None and latest.status == JobStatus.QUEUED:
            # None while it is still recent, or once a worker has taken it meanwhile.
            setup_job = jobs.requeue_if_resumable(latest.id, latest.attempt, None)
        elif not status.is_setup_running(latest):
            setup_job = jobs_service.create_system_job(session, setup.job_type)
    # Commits the toggle, with the setup job if there is one, before it goes on the queue.
    session.commit()
    logger.info("Feature %s turned %s by %s", key, "on" if enabled else "off", actor)
    if setup_job is not None:
        runner.enqueue_system_job(session, setup_job)
    return status.get_state(session, key)


def record_setup_done(session: Session, key: str) -> None:
    """Record that the feature's setup finished at its current version, and commit."""
    setup = status.get_feature(key).setup
    if setup is None:
        raise ValueError(f"Feature {key!r} has no setup step")
    FeatureToggleDAO(session).set_setup_version(key, setup.version)
    session.commit()
    logger.info("Feature %s set up at %s", key, setup.version)
