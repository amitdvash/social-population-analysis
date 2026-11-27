from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from src.clients.postgres import Base
from src.db_models import import_all_models
from tests.conftest import ALEMBIC_INI


def test_migrations_apply_to_empty_database_and_match_models(migrated_engine: Engine) -> None:
    import_all_models()
    with migrated_engine.connect() as connection:
        # Same comparison options as env.py, so the test sees what autogenerate sees.
        context = MigrationContext.configure(connection, opts={"compare_server_default": True})
        diff = compare_metadata(context, Base.metadata)

    assert diff == [], "models and migrations differ; run `uv run alembic revision --autogenerate`"


def test_migration_history_has_one_head() -> None:
    heads = ScriptDirectory.from_config(Config(ALEMBIC_INI)).get_heads()

    # Two heads mean two branches each added a migration on the same parent.
    assert len(heads) <= 1, f"multiple heads {heads}; point your down_revision at main's head"
