import threading
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from src.config import settings
from src.jobs import tasks
from src.jobs.constants import JOB_TYPES, JobQueue, JobTypeConfig
from tests.jobs import analysis_example, handlers

TEST_JOB_TYPES = {
    "record": JobTypeConfig("tests.jobs.handlers.record_context", JobQueue.LIGHT, 60),
    "heavy_record": JobTypeConfig("tests.jobs.handlers.record_context", JobQueue.HEAVY, 3600),
    "progress": JobTypeConfig("tests.jobs.handlers.report_progress", JobQueue.LIGHT, 60),
    "report_twice": JobTypeConfig("tests.jobs.handlers.report_twice", JobQueue.LIGHT, 60),
    "app_error": JobTypeConfig("tests.jobs.handlers.raise_app_error", JobQueue.LIGHT, 60),
    "run_out_of_quota": JobTypeConfig("tests.jobs.handlers.run_out_of_quota", JobQueue.LIGHT, 60),
    "with_options": JobTypeConfig(
        "tests.jobs.handlers.record_context",
        JobQueue.LIGHT,
        60,
        resume_options="tests.jobs.handlers.list_options",
    ),
    "with_description": JobTypeConfig(
        "tests.jobs.handlers.record_context",
        JobQueue.LIGHT,
        60,
        describe_params="tests.jobs.handlers.describe_questions",
    ),
    "crash": JobTypeConfig("tests.jobs.handlers.crash", JobQueue.LIGHT, 60),
    "time_out": JobTypeConfig("tests.jobs.handlers.time_out", JobQueue.LIGHT, 60),
    "wait_for_heartbeat": JobTypeConfig(
        "tests.jobs.handlers.wait_for_heartbeat", JobQueue.LIGHT, 60
    ),
    "write_batches": JobTypeConfig("tests.jobs.handlers.write_batches", JobQueue.LIGHT, 60),
}


@pytest.fixture
def job_types(monkeypatch: pytest.MonkeyPatch) -> None:
    """Register the test handlers next to the real ones."""
    for name, config in TEST_JOB_TYPES.items():
        monkeypatch.setitem(JOB_TYPES, name, config)
    monkeypatch.setattr(handlers, "received", [])
    monkeypatch.setattr(handlers, "heartbeat_written", threading.Event())
    monkeypatch.setattr(handlers, "processed_batches", [])
    monkeypatch.setattr(handlers, "during_batch", None)
    monkeypatch.setattr(handlers, "crash_at_batch", None)
    monkeypatch.setattr(handlers, "between_reports", None)
    monkeypatch.setattr(handlers, "options", [])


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
