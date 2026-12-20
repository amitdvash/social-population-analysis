from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import fakeredis
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.models import User
from src.clients import redis as redis_client
from src.clients.postgres import get_db
from src.config import settings
from src.main import create_app
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import FAST_PASSWORD_HASH, OWNER_EMAIL, make_user
from tests.db import ALEMBIC_INI, rolled_back_session, superuser_url


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[Engine]:
    """Engine for a throwaway database created for this test run and migrated to head.

    The database sits next to the configured one, so the developer's data is untouched,
    and it is dropped when the run ends. The superuser creates it and the app's role owns
    and migrates it, as on the server.
    """
    name = f"test_{uuid4().hex}"
    admin_engine = create_engine(superuser_url(), isolation_level="AUTOCOMMIT")
    owner = admin_engine.dialect.identifier_preparer.quote(settings.postgres_app_user)
    try:
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}" OWNER {owner}'))
        engine = create_engine(settings.database_url.set(database=name))
        try:
            with engine.begin() as connection:
                config = Config(ALEMBIC_INI)
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
            yield engine
        finally:
            engine.dispose()
            with admin_engine.connect() as connection:
                connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    finally:
        admin_engine.dispose()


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
