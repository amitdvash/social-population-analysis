"""add the stopped job status

Revision ID: a5c2e8f1d3b7
Revises: 79fdd82c4261
Create Date: 2026-12-24 14:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "a5c2e8f1d3b7"
down_revision: str | Sequence[str] | None = "79fdd82c4261"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUSES = "'queued', 'running', 'succeeded', 'failed', 'interrupted', 'cancelled'"


def upgrade() -> None:
    # Autogenerate does not compare check constraints.
    op.drop_constraint(op.f("ck_jobs_status"), "jobs", type_="check")
    op.create_check_constraint(op.f("ck_jobs_status"), "jobs", f"status IN ({STATUSES}, 'stopped')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_status"), "jobs", type_="check")
    # The old constraint has no 'stopped'. Interrupted is the old status closest to it: the
    # run stopped before it finished, and resume still continues it.
    op.execute("UPDATE jobs SET status = 'interrupted' WHERE status = 'stopped'")
    op.create_check_constraint(op.f("ck_jobs_status"), "jobs", f"status IN ({STATUSES})")
