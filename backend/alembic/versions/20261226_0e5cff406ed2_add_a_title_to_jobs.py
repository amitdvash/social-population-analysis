"""add a title to jobs

Revision ID: 0e5cff406ed2
Revises: c4d81f6a90e2
Create Date: 2026-12-26 13:38:25.699604

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0e5cff406ed2"
down_revision: str | Sequence[str] | None = "c4d81f6a90e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("title", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "title")
