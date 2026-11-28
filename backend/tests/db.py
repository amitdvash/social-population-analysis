"""Database helpers for tests; the fixtures that use them live in ``conftest.py``."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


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
