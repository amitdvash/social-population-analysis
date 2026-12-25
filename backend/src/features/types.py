from pydantic import BaseModel, ConfigDict

from src.features.constants import Feature, FeatureStatus
from src.jobs.models import Job


class FeatureState(BaseModel):
    """A registered feature, whether it is on, and whether the server is ready for it."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    feature: Feature
    status: FeatureStatus
    # Why it needs setup; only for NEEDS_SETUP.
    reason: str | None = None
    # The setup job running now; only for SETTING_UP.
    setup_job: Job | None = None
