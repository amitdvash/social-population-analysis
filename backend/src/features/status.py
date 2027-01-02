"""Each registered feature's state: off, ready, or on but waiting for the server's setup.

The rule for every feature: its routes, pages and results need it on; starting or
resuming a run of its job types, or another action that uses what it needs, needs it on
and ready. So results stay readable while the feature waits, e.g. after a model revision
changes.

Apart from service.py, which changes the state, because the jobs module imports this file to
refuse a feature's jobs, and service.py imports the jobs module to queue setup jobs.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from src.config import settings
from src.features.constants import FEATURES, Feature, FeatureStatus
from src.features.dao import FeatureToggleDAO
from src.features.exceptions import (
    FeatureDisabledError,
    FeatureNotFoundError,
    FeatureNotReadyError,
)
from src.features.models import FeatureToggle
from src.features.types import FeatureState
from src.jobs.constants import RESUMABLE_QUEUED_AFTER, JobStatus
from src.jobs.dao import JobDAO
from src.jobs.models import Job
from src.shared.imports import load_function

SETUP_STOPPED_REASON = "The setup stopped before it finished."
SETUP_WAITING_REASON = (
    "The setup has waited in the queue for over an hour, maybe behind long runs on its "
    "worker. Run setup puts it back in the queue."
)


def get_feature(key: str) -> Feature:
    """Return the registered feature with this key.

    Raises:
        FeatureNotFoundError: no such feature.
    """
    feature = FEATURES.get(key)
    if feature is None:
        raise FeatureNotFoundError(key)
    return feature


def list_states(session: Session) -> list[FeatureState]:
    """Return the state of every registered feature, in registry order."""
    toggles = {toggle.key: toggle for toggle in FeatureToggleDAO(session).list_all()}
    return [_state(session, feature, toggles.get(feature.key)) for feature in FEATURES.values()]


def get_state(session: Session, key: str) -> FeatureState:
    """Return one feature's state.

    Raises:
        FeatureNotFoundError: no such feature.
    """
    return _state(session, get_feature(key), FeatureToggleDAO(session).get(key))


def list_enabled(session: Session) -> list[FeatureState]:
    """Return the state of every feature that is on, ready or not."""
    return [state for state in list_states(session) if state.status is not FeatureStatus.OFF]


def is_usable(session: Session, key: str) -> bool:
    """Whether the feature is on and ready."""
    return _is_ready(get_state(session, key))


def require_enabled(session: Session, key: str) -> None:
    """Raise unless the feature is on.

    Raises:
        FeatureDisabledError: the feature is off.
    """
    feature = get_feature(key)
    toggle = FeatureToggleDAO(session).get(key)
    if not _is_on(feature, toggle):
        raise FeatureDisabledError(feature.name)


def require_usable(session: Session, key: str) -> None:
    """Raise unless the feature is on and ready.

    Raises:
        FeatureDisabledError: the feature is off.
        FeatureNotReadyError: the feature is on, but needs setup or is being set up.
    """
    state = get_state(session, key)
    if state.status is FeatureStatus.OFF:
        raise FeatureDisabledError(state.feature.name)
    if not _is_ready(state):
        raise FeatureNotReadyError(state.feature.name, state.reason)


def require_job_type_enabled(session: Session, job_type: str) -> None:
    """Raise unless the feature the job type belongs to is on; core types pass.

    Raises:
        FeatureDisabledError: the feature is off.
    """
    for feature in FEATURES.values():
        if job_type in feature.job_types:
            require_enabled(session, feature.key)


def require_job_type_usable(session: Session, job_type: str) -> None:
    """Raise unless the feature the job type belongs to is on and ready; core types pass.

    Raises:
        FeatureDisabledError: the feature is off.
        FeatureNotReadyError: the feature is on, but needs setup or is being set up.
    """
    for feature in FEATURES.values():
        if job_type in feature.job_types:
            require_usable(session, feature.key)


def missing_settings(feature: Feature) -> list[str]:
    """The .env names of the required settings that are empty."""
    return [name.upper() for name in feature.required_settings if not getattr(settings, name)]


def is_setup_running(job: Job | None) -> bool:
    """Whether a setup job is running, or queued recently enough that a worker may still take it.

    A job queued for over RESUMABLE_QUEUED_AFTER may have been lost by the queue, as for
    project jobs, so the admin may queue it again.
    """
    if job is None:
        return False
    if job.status == JobStatus.QUEUED:
        return datetime.now(UTC) - job.queued_at < RESUMABLE_QUEUED_AFTER
    return job.status == JobStatus.RUNNING


def longest_prompt_tokens() -> int:
    """Return about how many tokens the longest prompt of any feature takes, on or off."""
    return max(
        (
            load_function(feature.longest_prompt)()
            for feature in FEATURES.values()
            if feature.longest_prompt is not None
        ),
        default=0,
    )


def _load_ready_check(path: str) -> Callable[[], str | None]:
    check: Callable[[], str | None] = load_function(path)
    return check


def _is_on(feature: Feature, toggle: FeatureToggle | None) -> bool:
    return feature.on_by_default if toggle is None else toggle.enabled


def _is_ready(state: FeatureState) -> bool:
    return state.status is FeatureStatus.READY


def _state(session: Session, feature: Feature, toggle: FeatureToggle | None) -> FeatureState:
    if not _is_on(feature, toggle):
        return FeatureState(feature=feature, status=FeatureStatus.OFF)
    missing = missing_settings(feature)
    if missing:
        return FeatureState(
            feature=feature,
            status=FeatureStatus.NEEDS_SETUP,
            reason=f"Set {', '.join(missing)} in the server's .env file, then restart the server.",
        )
    if feature.ready_check is not None:
        reason = _load_ready_check(feature.ready_check)()
        if reason is not None:
            return FeatureState(feature=feature, status=FeatureStatus.NEEDS_SETUP, reason=reason)
    setup = feature.setup
    if setup is None or (toggle is not None and toggle.setup_version == setup.version):
        return FeatureState(feature=feature, status=FeatureStatus.READY)
    job = JobDAO(session).latest_system_job(setup.job_type)
    if is_setup_running(job):
        return FeatureState(feature=feature, status=FeatureStatus.SETTING_UP, setup_job=job)
    reason = setup.description
    if job is not None and job.status == JobStatus.FAILED:
        reason = f"The setup failed: {job.error_message}"
    elif job is not None and job.status == JobStatus.QUEUED:
        reason = SETUP_WAITING_REASON
    elif job is not None and job.status != JobStatus.SUCCEEDED:
        reason = SETUP_STOPPED_REASON
    return FeatureState(feature=feature, status=FeatureStatus.NEEDS_SETUP, reason=reason)
