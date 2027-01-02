"""add the llm models each user added

Revision ID: cf977d1a2f9c
Revises: b3f7a1c86e24
Create Date: 2026-12-29 09:04:11.254544

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "cf977d1a2f9c"
down_revision: str | Sequence[str] | None = "b3f7a1c86e24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.create_table(
        "added_llm_models",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_added_llm_models_user_id_users")
        ),
        sa.PrimaryKeyConstraint("user_id", "provider", "model", name=op.f("pk_added_llm_models")),
    )


def downgrade() -> None:

    op.drop_table("added_llm_models")
