from typing import Self

from pydantic import BaseModel

from src.features.constants import FeatureStatus
from src.features.types import FeatureState
from src.jobs.schemas import JobProgress


class EnabledFeatureOut(BaseModel):
    """A feature that is on, so the site shows its pages; new runs need it ready too."""

    key: str
    ready: bool
    # Why a new run cannot start yet; only when not ready.
    reason: str | None

    @classmethod
    def from_state(cls, state: FeatureState) -> Self:
        ready = state.status is FeatureStatus.READY
        reason = None if ready else state.reason or "Its setup is still running."
        return cls(key=state.feature.key, ready=ready, reason=reason)


class FeatureOut(BaseModel):
    key: str
    name: str
    description: str
    enabled: bool
    status: FeatureStatus
    # Why it is not ready; only when status is needs_setup.
    reason: str | None
    # The running setup's progress; only when status is setting_up.
    setup_progress: JobProgress | None
    # Its setup step can run now: turning the feature on again runs it.
    can_run_setup: bool

    @classmethod
    def from_state(cls, state: FeatureState) -> Self:
        job = state.setup_job
        return cls(
            key=state.feature.key,
            name=state.feature.name,
            description=state.feature.description,
            enabled=state.status is not FeatureStatus.OFF,
            status=state.status,
            reason=state.reason,
            can_run_setup=(
                state.status is FeatureStatus.NEEDS_SETUP and state.feature.setup is not None
            ),
            setup_progress=(
                None
                if job is None
                else JobProgress(done=job.progress_done, total=job.progress_total)
            ),
        )


class FeatureChangeIn(BaseModel):
    enabled: bool
