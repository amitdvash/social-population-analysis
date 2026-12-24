"""add features table and system jobs

Revision ID: 21fbba9da664
Revises: 79fdd82c4261
Create Date: 2026-12-20 00:14:24.045477

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "21fbba9da664"
down_revision: str | Sequence[str] | None = "79fdd82c4261"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Every feature registered when this migration was written, with emotions' setup version
# then (src.emotions.constants.MODELS_VERSION). Copied, not imported: a migration must give
# the same result whatever the code becomes.
EXISTING_FEATURES = ("emotions", "questionnaires", "topics", "password_reset_email")
EMOTIONS_SETUP_VERSION = (
    "Horizon-Labs/multilingual-sentiment-base@527798bdff86b0e3edf1df2a61361879ca41e7ec,"
    "Horizon-Labs/multilingual-emotions-base@e45e74a580a979d0be0fa6e2576da93e3ce759d2"
)


def upgrade() -> None:
    features = op.create_table(
        "features",
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("setup_version", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_features")),
    )
    op.alter_column("jobs", "project_id", existing_type=sa.INTEGER(), nullable=True)
    op.alter_column("jobs", "requested_by", existing_type=sa.INTEGER(), nullable=True)
    op.create_check_constraint(
        op.f("ck_jobs_system_job"), "jobs", "(project_id IS NULL) = (requested_by IS NULL)"
    )
    # An installation that already has users keeps every feature on, with the emotion
    # models it already installed by hand counted as set up, so nothing changes for it. A
    # new one starts with every feature off, and its installer turns on the ones it wants.
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM users)")):
        op.bulk_insert(
            features,
            [
                {
                    "key": key,
                    "enabled": True,
                    "setup_version": EMOTIONS_SETUP_VERSION if key == "emotions" else None,
                }
                for key in EXISTING_FEATURES
            ],
        )


def downgrade() -> None:
    # System jobs cannot exist without a project.
    op.execute("DELETE FROM jobs WHERE project_id IS NULL")
    op.drop_constraint(op.f("ck_jobs_system_job"), "jobs", type_="check")
    op.alter_column("jobs", "requested_by", existing_type=sa.INTEGER(), nullable=False)
    op.alter_column("jobs", "project_id", existing_type=sa.INTEGER(), nullable=False)
    op.drop_table("features")
