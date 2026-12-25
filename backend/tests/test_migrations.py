from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

from src.clients.postgres import Base
from src.db_models import import_all_models
from tests.db import ALEMBIC_INI, migrate, throwaway_database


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


FEATURES_REVISION = "21fbba9da664"
# The models pinned when the migration was written, which it counts as set up; it must not
# follow later pins.
EMOTIONS_SETUP_VERSION = (
    "Horizon-Labs/multilingual-sentiment-base@527798bdff86b0e3edf1df2a61361879ca41e7ec,"
    "Horizon-Labs/multilingual-emotions-base@e45e74a580a979d0be0fa6e2576da93e3ce759d2"
)


def test_an_installation_with_users_keeps_every_feature_on_and_a_new_one_starts_off() -> None:
    for has_users in (True, False):
        with throwaway_database() as engine:
            migrate(engine, f"{FEATURES_REVISION}-1")
            if has_users:
                with engine.begin() as connection:
                    connection.execute(
                        text(
                            "INSERT INTO users (email, full_name, password_hash, role, is_active,"
                            " must_change_password, token_version)"
                            " VALUES ('admin@lab.example', 'Admin', 'x', 'admin', true, false, 1)"
                        )
                    )
            migrate(engine, FEATURES_REVISION)
            with engine.connect() as connection:
                rows = connection.execute(
                    text("SELECT key, enabled, setup_version FROM features ORDER BY key")
                ).all()

        if has_users:
            assert rows == [
                ("emotions", True, EMOTIONS_SETUP_VERSION),
                ("password_reset_email", True, None),
                ("questionnaires", True, None),
                ("topics", True, None),
            ]
        else:
            assert rows == []
