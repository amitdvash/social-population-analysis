from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.config import settings
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import make_user

OWNER_EMAIL = "owner@lab.example"


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A DATA_DIR of the test's own, so uploads never touch the developer's data."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    return tmp_path


@pytest.fixture
def owner(db_session: Session) -> User:
    return make_user(db_session, email=OWNER_EMAIL)


@pytest.fixture
def project(db_session: Session, owner: User) -> Project:
    return projects_service.create_project(db_session, owner, "Pilot")


@pytest.fixture
def access(project: Project, owner: User) -> ProjectAccess:
    return ProjectAccess(project_id=project.id, user=owner, role=ProjectRole.OWNER)
