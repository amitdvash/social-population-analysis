from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from src.clients.postgres import Base
from src.projects.constants import PROJECT_NAME_MAX_LENGTH, ProjectRole


class Project(Base):
    """A shared workspace; every dataset, job and result belongs to one."""

    __tablename__ = "projects"
    # Load created_at from the INSERT's RETURNING, so it is set right after a flush.
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(PROJECT_NAME_MAX_LENGTH))
    # A record of who created the project; access comes only from project_members.
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProjectMember(Base):
    """One user's membership and role in one project."""

    __tablename__ = "project_members"
    __table_args__ = (
        CheckConstraint(
            f"role IN ({', '.join(repr(role.value) for role in ProjectRole)})", name="role"
        ),
    )
    __mapper_args__ = {"eager_defaults": True}

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    # Indexed for "my projects"; the primary key only serves lookups by project first.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(10))
    added_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
