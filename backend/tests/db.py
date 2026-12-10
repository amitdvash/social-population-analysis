"""Database helpers for tests; the fixtures that use them live in ``conftest.py``."""

import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

LOCK_WAIT_TIMEOUT_SECONDS = 10


@contextmanager
def rolled_back_session(engine: Engine) -> Generator[Session]:
    """Yield a session whose work, commits included, is rolled back at the end.

    Commits only release a savepoint inside one outer transaction, so code under test
    can call ``session.commit()`` as it does in production.
    """
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


def wait_until_a_connection_waits_for_a_lock(engine: Engine) -> None:
    """Return once another connection to the database is blocked on a lock; fail after 10 s."""
    deadline = time.monotonic() + LOCK_WAIT_TIMEOUT_SECONDS
    with engine.connect() as connection:
        while time.monotonic() < deadline:
            # pg_stat_activity is read once per transaction; without this every poll sees the first.
            connection.execute(text("SELECT pg_stat_clear_snapshot()"))
            waiting = connection.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            )
            if waiting:
                return
            time.sleep(0.01)
    pytest.fail("The second request never waited for the lock.")
