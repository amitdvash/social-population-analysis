"""add datasets table

Revision ID: 7621a1512f08
Revises: 3c6c4556211c
Create Date: 2026-12-05 15:30:57.146431

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7621a1512f08"
down_revision: str | Sequence[str] | None = "3c6c4556211c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "datasets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("storage_dir", sa.String(length=255), nullable=False),
        sa.Column("authors_read", sa.Integer(), nullable=False),
        sa.Column("authors_kept", sa.Integer(), nullable=False),
        sa.Column("posts_read", sa.Integer(), nullable=False),
        sa.Column("posts_kept", sa.Integer(), nullable=False),
        sa.Column("rejected_authors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("rejected_posts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("column_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name=op.f("fk_datasets_project_id_projects")
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name=op.f("fk_datasets_uploaded_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_datasets")),
        sa.UniqueConstraint("project_id", "name", name=op.f("uq_datasets_project_id_name")),
    )


def downgrade() -> None:
    op.drop_table("datasets")
