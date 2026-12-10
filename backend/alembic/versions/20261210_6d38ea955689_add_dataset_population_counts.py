"""add dataset population counts

Revision ID: 6d38ea955689
Revises: 7621a1512f08
Create Date: 2026-12-10 11:20:26.121171

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "6d38ea955689"
down_revision: str | Sequence[str] | None = "7621a1512f08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "datasets",
        sa.Column("population_counts", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("datasets", sa.Column("authors_without_population", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("datasets", "authors_without_population")
    op.drop_column("datasets", "population_counts")
