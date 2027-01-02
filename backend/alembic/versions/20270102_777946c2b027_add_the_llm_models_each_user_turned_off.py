"""add the llm models each user turned off

Revision ID: 777946c2b027
Revises: cf977d1a2f9c
Create Date: 2027-01-02 14:56:31.215838

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "777946c2b027"
down_revision: str | Sequence[str] | None = "cf977d1a2f9c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "hidden_llm_models",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_hidden_llm_models_user_id_users")
        ),
        sa.PrimaryKeyConstraint("user_id", "provider", "model", name=op.f("pk_hidden_llm_models")),
    )


def downgrade() -> None:
    op.drop_table("hidden_llm_models")
