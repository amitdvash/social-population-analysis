from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.clients.postgres import Base
from src.datasets.constants import DATASET_NAME_MAX_LENGTH


class Dataset(Base):
    """One uploaded dataset: where its Parquet files are and how they were built.

    The posts and authors themselves stay in Parquet, read through ``ParquetDAO``.
    """

    __tablename__ = "datasets"
    # Also serves the project's dataset list, which filters by project_id.
    __table_args__ = (UniqueConstraint("project_id", "name"),)
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(DATASET_NAME_MAX_LENGTH))
    # Relative to DATA_DIR, e.g. "datasets/<uuid hex>", so moving the data directory
    # only means changing the setting.
    storage_dir: Mapped[str] = mapped_column(String(255))
    authors_read: Mapped[int]
    authors_kept: Mapped[int]
    posts_read: Mapped[int]
    posts_kept: Mapped[int]
    # RejectionReason -> count, as in IngestionReport.
    rejected_authors: Mapped[dict[str, int]] = mapped_column(JSONB)
    rejected_posts: Mapped[dict[str, int]] = mapped_column(JSONB)
    # Population value -> kept authors; both NULL when no population column was mapped.
    population_counts: Mapped[dict[str, int] | None] = mapped_column(JSONB)
    authors_without_population: Mapped[int | None]
    # The ColumnMapping exactly as sent, so anyone can see how the dataset was built.
    column_mapping: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
