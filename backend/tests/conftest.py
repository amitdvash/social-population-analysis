from collections.abc import Callable, Iterator
from pathlib import Path

import fakeredis
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.models import User
from src.clients import redis as redis_client
from src.clients.postgres import get_db
from src.config import settings
from src.features.constants import FEATURES
from src.features.models import FeatureToggle
from src.main import create_app
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import FAST_PASSWORD_HASH, OWNER_EMAIL, make_user
from tests.db import migrate, rolled_back_session, throwaway_database


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[Engine]:
    """Engine for a throwaway database created for this test run and migrated to head."""
    with throwaway_database() as engine:
        migrate(engine, "head")
        yield engine


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    """A session on the migrated test database; nothing it writes outlives the test."""
    with rolled_back_session(migrated_engine) as session:
        yield session


@pytest.fixture
def fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "_password_hash", FAST_PASSWORD_HASH)
    monkeypatch.setattr(security, "DUMMY_HASH", FAST_PASSWORD_HASH.hash("dummy"))


@pytest.fixture
def app(db_session: Session, fast_password_hashing: None) -> FastAPI:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    # HTTPS, so the client sends the session cookie whatever SESSION_COOKIE_SECURE is.
    return TestClient(app, base_url="https://testserver")


@pytest.fixture
def owner(db_session: Session) -> User:
    return make_user(db_session, email=OWNER_EMAIL)


@pytest.fixture
def project(db_session: Session, owner: User) -> Project:
    return projects_service.create_project(db_session, owner, "Pilot")


@pytest.fixture
def access(project: Project, owner: User) -> ProjectAccess:
    return ProjectAccess(project_id=project.id, user=owner, role=ProjectRole.OWNER)


@pytest.fixture
def redis_server(monkeypatch: pytest.MonkeyPatch) -> fakeredis.FakeServer:
    """An in-memory Redis of its own for each test, so queues never carry over."""
    server = fakeredis.FakeServer()
    monkeypatch.setattr(redis_client, "get_redis", lambda: fakeredis.FakeRedis(server=server))
    return server


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A DATA_DIR of the test's own, so uploads never touch the developer's data."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    return tmp_path


TurnOnFeatures = Callable[..., None]


@pytest.fixture
def turn_on_features(db_session: Session) -> TurnOnFeatures:
    """Turn features on, set up, as on an installation that uses them.

    A test database starts like a new installation, with every feature off except
    those that start on (``on_by_default``).
    """

    def turn_on(*keys: str) -> None:
        for key in keys:
            setup = FEATURES[key].setup
            db_session.add(
                FeatureToggle(
                    key=key, enabled=True, setup_version=None if setup is None else setup.version
                )
            )
        db_session.flush()

    return turn_on
