"""add job heartbeat, queued_at and the interrupted status

Revision ID: 83aabaa0ff5c
Revises: 3c6c4556211c
Create Date: 2026-12-05 17:49:46.621906

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "83aabaa0ff5c"
down_revision: str | Sequence[str] | None = "3c6c4556211c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUSES = "'queued', 'running', 'succeeded', 'failed'"


def upgrade() -> None:
    # Nullable first, so existing rows get their creation time instead of the migration's.
    op.add_column("jobs", sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE jobs SET queued_at = created_at")
    op.alter_column("jobs", "queued_at", nullable=False, server_default=sa.text("now()"))
    op.add_column("jobs", sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True))
    # Autogenerate does not compare check constraints.
    op.drop_constraint(op.f("ck_jobs_status"), "jobs", type_="check")
    op.create_check_constraint(
        op.f("ck_jobs_status"), "jobs", f"status IN ({STATUSES}, 'interrupted')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_status"), "jobs", type_="check")
    # The old constraint has no 'interrupted'; such a job did stop without finishing.
    op.execute("UPDATE jobs SET status = 'failed' WHERE status = 'interrupted'")
    op.create_check_constraint(op.f("ck_jobs_status"), "jobs", f"status IN ({STATUSES})")
    op.drop_column("jobs", "heartbeat_at")
    op.drop_column("jobs", "queued_at")
