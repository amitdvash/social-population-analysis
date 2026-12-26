"""Database helpers for tests; the fixtures that use them live in ``conftest.py``."""

import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.orm import Session

from src.config import ENV_FILE, settings

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

LOCK_WAIT_TIMEOUT_SECONDS = 10


class BootstrapSuperuser(BaseSettings):
    """The superuser Postgres creates on a new volume (POSTGRES_USER).

    The app's role cannot create databases, so tests use this one to create and drop
    theirs. The app's settings never read it.
    """

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    postgres_user: str
    postgres_password: SecretStr


def superuser_url() -> URL:
    """URL of the configured database, connecting as the bootstrap superuser."""
    superuser = BootstrapSuperuser()  # pyright: ignore[reportCallIssue]
    return settings.database_url.set(
        username=superuser.postgres_user, password=superuser.postgres_password.get_secret_value()
    )


@contextmanager
def throwaway_database() -> Iterator[Engine]:
    """Yield an engine for a new, empty database, dropped at the end.

    The database sits next to the configured one, so the developer's data is untouched.
    The superuser creates it and the app's role owns and migrates it, as on the server.
    """
    name = f"test_{uuid4().hex}"
    admin_engine = create_engine(superuser_url(), isolation_level="AUTOCOMMIT")
    owner = admin_engine.dialect.identifier_preparer.quote(settings.postgres_app_user)
    try:
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}" OWNER {owner}'))
        engine = create_engine(settings.database_url.set(database=name))
        try:
            yield engine
        finally:
            engine.dispose()
            with admin_engine.connect() as connection:
                connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    finally:
        admin_engine.dispose()


def migrate(engine: Engine, revision: str) -> None:
    """Upgrade the engine's database to the Alembic revision."""
    with engine.begin() as connection:
        config = Config(ALEMBIC_INI)
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


def migrate_down(engine: Engine, revision: str) -> None:
    """Downgrade the engine's database to the Alembic revision."""
    with engine.begin() as connection:
        config = Config(ALEMBIC_INI)
        config.attributes["connection"] = connection
        command.downgrade(config, revision)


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
