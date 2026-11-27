from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from src.config import settings

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[Engine]:
    """Engine for a throwaway database created for this test run and migrated to head.

    The database sits next to the configured one, so the developer's data is untouched,
    and it is dropped when the run ends.
    """
    name = f"test_{uuid4().hex}"
    admin_engine = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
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


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    """A session on the migrated test database; nothing it writes outlives the test."""
    with rolled_back_session(migrated_engine) as session:
        yield session
