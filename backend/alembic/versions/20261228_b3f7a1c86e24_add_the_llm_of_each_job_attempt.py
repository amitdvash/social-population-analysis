"""add the llm of each job attempt

Revision ID: b3f7a1c86e24
Revises: 7d1e4b92c5a8
Create Date: 2026-12-28 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b3f7a1c86e24"
down_revision: str | Sequence[str] | None = "7d1e4b92c5a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("job_attempts", sa.Column("llm_provider", sa.Text(), nullable=True))
    op.add_column("job_attempts", sa.Column("llm_model", sa.Text(), nullable=True))
    # Until now every attempt asked what its job's params chose.
    op.execute(
        "UPDATE job_attempts SET llm_provider = jobs.params ->> 'provider',"
        " llm_model = jobs.params ->> 'model'"
        " FROM jobs WHERE jobs.id = job_attempts.job_id AND jobs.type = 'questionnaire'"
    )


def downgrade() -> None:
    op.drop_column("job_attempts", "llm_model")
    op.drop_column("job_attempts", "llm_provider")
