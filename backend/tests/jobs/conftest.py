import threading
from pathlib import Path

import fakeredis
import pytest
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.clients import redis as redis_client
from src.config import settings
from src.jobs import tasks
from src.jobs.constants import JOB_TYPES, JobQueue, JobTypeConfig
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import make_user
from tests.jobs import analysis_example, handlers

TEST_JOB_TYPES = {
    "record": JobTypeConfig("tests.jobs.handlers.record_context", JobQueue.LIGHT, 60),
    "heavy_record": JobTypeConfig("tests.jobs.handlers.record_context", JobQueue.HEAVY, 3600),
    "progress": JobTypeConfig("tests.jobs.handlers.report_progress", JobQueue.LIGHT, 60),
    "report_twice": JobTypeConfig("tests.jobs.handlers.report_twice", JobQueue.LIGHT, 60),
    "app_error": JobTypeConfig("tests.jobs.handlers.raise_app_error", JobQueue.LIGHT, 60),
    "crash": JobTypeConfig("tests.jobs.handlers.crash", JobQueue.LIGHT, 60),
    "time_out": JobTypeConfig("tests.jobs.handlers.time_out", JobQueue.LIGHT, 60),
    "wait_for_heartbeat": JobTypeConfig(
        "tests.jobs.handlers.wait_for_heartbeat", JobQueue.LIGHT, 60
    ),
    "write_batches": JobTypeConfig("tests.jobs.handlers.write_batches", JobQueue.LIGHT, 60),
}


@pytest.fixture
def job_types(monkeypatch: pytest.MonkeyPatch) -> None:
    """Register the test handlers; the real registry has no entries yet."""
    for name, config in TEST_JOB_TYPES.items():
        monkeypatch.setitem(JOB_TYPES, name, config)
    monkeypatch.setattr(handlers, "received", [])
    monkeypatch.setattr(handlers, "heartbeat_written", threading.Event())
    monkeypatch.setattr(handlers, "processed_batches", [])
    monkeypatch.setattr(handlers, "crash_at_batch", None)
    monkeypatch.setattr(handlers, "between_reports", None)


@pytest.fixture
def redis_server(monkeypatch: pytest.MonkeyPatch) -> fakeredis.FakeServer:
    """An in-memory Redis of its own for each test, so queues never carry over."""
    server = fakeredis.FakeServer()
    monkeypatch.setattr(redis_client, "get_redis", lambda: fakeredis.FakeRedis(server=server))
    return server


@pytest.fixture
def task_sessions(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Open run_job's session on the test's connection, so its commits are rolled back too."""
    monkeypatch.setattr(
        tasks,
        "SessionLocal",
        lambda: Session(
            bind=db_session.connection(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ),
    )


@pytest.fixture
def example_modules(task_sessions: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Register the modules of analysis_example.py, with a data directory of the test's own."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    for module, handler in [
        (analysis_example.MODULE, "tests.jobs.analysis_example.run"),
        (analysis_example.AUTHOR_MODULE, "tests.jobs.analysis_example.run_author"),
    ]:
        monkeypatch.setitem(JOB_TYPES, module.name, JobTypeConfig(handler, JobQueue.LIGHT, 60))
    # The handler opens its own session, like a real one; keep it on the test's connection.
    monkeypatch.setattr(analysis_example, "SessionLocal", lambda: tasks.SessionLocal())


@pytest.fixture
def owner(db_session: Session) -> User:
    return make_user(db_session, email="owner@lab.example")


@pytest.fixture
def project(db_session: Session, owner: User) -> Project:
    return projects_service.create_project(db_session, owner, "Pilot")


@pytest.fixture
def access(project: Project, owner: User) -> ProjectAccess:
    return ProjectAccess(project_id=project.id, user=owner, role=ProjectRole.OWNER)
