"""add llm_api_keys table

Revision ID: 25315718b007
Revises: c4d81f6a90e2
Create Date: 2026-12-26 09:06:49.362080

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "25315718b007"
down_revision: str | Sequence[str] | None = "c4d81f6a90e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "llm_api_keys",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("encrypted_key", sa.LargeBinary(), nullable=False),
        sa.Column("last_characters", sa.String(length=4), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_llm_api_keys_user_id_users")
        ),
        sa.PrimaryKeyConstraint("user_id", "provider", name=op.f("pk_llm_api_keys")),
    )


def downgrade() -> None:
    op.drop_table("llm_api_keys")
