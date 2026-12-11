"""add the cancelled job status

Revision ID: 415056e7b451
Revises: 6d38ea955689
Create Date: 2026-12-11 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "415056e7b451"
down_revision: str | Sequence[str] | None = "6d38ea955689"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUSES = "'queued', 'running', 'succeeded', 'failed', 'interrupted'"


def upgrade() -> None:
    # Autogenerate does not compare check constraints.
    op.drop_constraint(op.f("ck_jobs_status"), "jobs", type_="check")
    op.create_check_constraint(
        op.f("ck_jobs_status"), "jobs", f"status IN ({STATUSES}, 'cancelled')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_status"), "jobs", type_="check")
    # The old constraint has no 'cancelled'; such a job did stop without finishing. The error
    # tells the user why, so it is not mistaken for a crash and resumed by accident.
    op.execute(
        "UPDATE jobs SET status = 'failed', error_code = 'cancelled', "
        "error_message = 'The job was cancelled.' WHERE status = 'cancelled'"
    )
    op.create_check_constraint(op.f("ck_jobs_status"), "jobs", f"status IN ({STATUSES})")
