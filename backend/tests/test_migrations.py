from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, create_engine, text

from src.clients.postgres import Base
from src.config import settings
from src.db_models import import_all_models

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture
def empty_database_url() -> Iterator[URL]:
    """Create a throwaway database next to the configured one, so its data is untouched."""
    name = f"migrations_test_{uuid4().hex}"
    admin_engine = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            yield settings.database_url.set(database=name)
        finally:
            with admin_engine.connect() as connection:
                connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    finally:
        admin_engine.dispose()


def test_migrations_apply_to_empty_database_and_match_models(empty_database_url: URL) -> None:
    engine = create_engine(empty_database_url)
    try:
        with engine.begin() as connection:
            config = Config(ALEMBIC_INI)
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

            import_all_models()
            # Same comparison options as env.py, so the test sees what autogenerate sees.
            context = MigrationContext.configure(connection, opts={"compare_server_default": True})
            diff = compare_metadata(context, Base.metadata)
    finally:
        engine.dispose()

    assert diff == [], "models and migrations differ; run `uv run alembic revision --autogenerate`"


def test_migration_history_has_one_head() -> None:
    heads = ScriptDirectory.from_config(Config(ALEMBIC_INI)).get_heads()

    # Two heads mean two branches each added a migration on the same parent.
    assert len(heads) <= 1, f"multiple heads {heads}; point your down_revision at main's head"
