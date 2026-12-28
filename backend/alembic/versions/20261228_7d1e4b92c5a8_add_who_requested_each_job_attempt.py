"""add who requested each job attempt

Revision ID: 7d1e4b92c5a8
Revises: 0e5cff406ed2
Create Date: 2026-12-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7d1e4b92c5a8"
down_revision: str | Sequence[str] | None = "0e5cff406ed2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Null for the attempts there are: who resumed them was never recorded.
    op.add_column("job_attempts", sa.Column("requested_by", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_job_attempts_requested_by_users"),
        "job_attempts",
        "users",
        ["requested_by"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_job_attempts_requested_by_users"), "job_attempts", type_="foreignkey"
    )
    op.drop_column("job_attempts", "requested_by")
