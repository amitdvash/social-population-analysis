from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.clients.postgres import Base
from src.features.constants import FEATURE_KEY_MAX_LENGTH


class FeatureToggle(Base):
    """Whether an admin turned a registered feature on; one with no row has its default."""

    __tablename__ = "features"
    __mapper_args__ = {"eager_defaults": True}

    key: Mapped[str] = mapped_column(String(FEATURE_KEY_MAX_LENGTH), primary_key=True)
    enabled: Mapped[bool]
    # The FeatureSetup.version of the last setup that succeeded; null until one has.
    setup_version: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
