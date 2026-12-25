"""add job attempts

Revision ID: c4d81f6a90e2
Revises: 21fbba9da664
Create Date: 2026-12-25 21:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4d81f6a90e2"
down_revision: str | Sequence[str] | None = "21fbba9da664"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_attempts",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("attempt", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(length=20), nullable=True),
        sa.Column("batches_at_start", sa.Integer(), nullable=True),
        sa.Column("first_batch_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('succeeded', 'failed', 'interrupted', 'cancelled', 'stopped')",
            name=op.f("ck_job_attempts_outcome"),
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], name=op.f("fk_job_attempts_job_id_jobs")),
        sa.PrimaryKeyConstraint("job_id", "attempt", name=op.f("pk_job_attempts")),
    )
    # Only the latest attempt is known: every resume overwrote the times of the one before.
    # A started_at before queued_at belongs to an earlier attempt, so this one never started.
    op.execute(
        """
        INSERT INTO job_attempts
            (job_id, attempt, queued_at, started_at, ended_at, outcome, batches_at_start)
        SELECT
            id,
            attempt,
            queued_at,
            CASE WHEN started_at >= queued_at THEN started_at END,
            CASE WHEN status NOT IN ('queued', 'running')
                THEN coalesce(finished_at, heartbeat_at) END,
            CASE WHEN status NOT IN ('queued', 'running') THEN status END,
            CASE WHEN attempt = 1 THEN 0 END
        FROM jobs
        """
    )


def downgrade() -> None:
    # started_at goes back to meaning the latest attempt's start.
    op.execute(
        """
        UPDATE jobs SET started_at = latest.started_at
        FROM (
            SELECT job_id, max(started_at) AS started_at FROM job_attempts GROUP BY job_id
        ) AS latest
        WHERE latest.job_id = jobs.id AND latest.started_at IS NOT NULL
        """
    )
    op.drop_table("job_attempts")
