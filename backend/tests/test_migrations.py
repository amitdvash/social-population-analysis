from datetime import UTC, datetime
from typing import Any

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

from src.clients.postgres import Base
from src.db_models import import_all_models
from tests.db import ALEMBIC_INI, migrate, migrate_down, throwaway_database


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


ATTEMPTS_REVISION = "c4d81f6a90e2"


def at(hour: int) -> datetime:
    return datetime(2026, 12, 24, hour, tzinfo=UTC)


def test_job_attempts_are_filled_from_existing_jobs_and_removed_by_the_downgrade() -> None:
    # status, attempt, started_at, finished_at, heartbeat_at; all were queued at 10:00.
    jobs: dict[int, tuple[Any, ...]] = {
        1: ("succeeded", 1, at(11), at(12), at(12)),
        2: ("running", 2, at(11), None, at(13)),
        3: ("interrupted", 2, at(11), None, at(13)),
        4: ("queued", 1, None, None, None),
        # Resumed at 10:00 after an attempt that started at 09:00, and not running yet.
        5: ("queued", 2, at(9), None, None),
        6: ("stopped", 2, at(9), at(11), None),
        7: ("failed", 1, None, at(10), None),
    }
    with throwaway_database() as engine:
        migrate(engine, f"{ATTEMPTS_REVISION}-1")
        with engine.begin() as connection:
            for job_id, (status, attempt, started, finished, heartbeat) in jobs.items():
                connection.execute(
                    text(
                        "INSERT INTO jobs (id, type, params, status, attempt, queued_at,"
                        " started_at, finished_at, heartbeat_at) VALUES (:id, 'x', '{}', :status,"
                        " :attempt, :queued, :started, :finished, :heartbeat)"
                    ),
                    {
                        "id": job_id,
                        "status": status,
                        "attempt": attempt,
                        "queued": at(10),
                        "started": started,
                        "finished": finished,
                        "heartbeat": heartbeat,
                    },
                )
        migrate(engine, ATTEMPTS_REVISION)
        with engine.begin() as connection:
            rows = connection.execute(
                text(
                    "SELECT job_id, attempt, queued_at, started_at, ended_at, outcome,"
                    " batches_at_start FROM job_attempts ORDER BY job_id"
                )
            ).all()
            # As if job 3 was resumed after the migration and ran again.
            connection.execute(
                text(
                    "INSERT INTO job_attempts (job_id, attempt, queued_at, started_at)"
                    " VALUES (3, 3, :queued, :started)"
                ),
                {"queued": at(14), "started": at(15)},
            )
        migrate_down(engine, f"{ATTEMPTS_REVISION}-1")
        with engine.connect() as connection:
            started = connection.execute(text("SELECT id, started_at FROM jobs ORDER BY id")).all()
            table = connection.scalar(text("SELECT to_regclass('job_attempts')"))

    assert rows == [
        (1, 1, at(10), at(11), at(12), "succeeded", 0),
        (2, 2, at(10), at(11), None, None, None),
        (3, 2, at(10), at(11), at(13), "interrupted", None),
        (4, 1, at(10), None, None, None, 0),
        (5, 2, at(10), None, None, None, None),
        (6, 2, at(10), None, at(11), "stopped", None),
        (7, 1, at(10), None, at(10), "failed", 0),
    ]
    assert table is None
    assert started == [
        (1, at(11)),
        (2, at(11)),
        (3, at(15)),
        (4, None),
        (5, at(9)),
        (6, at(9)),
        (7, None),
    ]


ATTEMPT_LLM_REVISION = "b3f7a1c86e24"


def test_attempts_of_questionnaire_jobs_get_the_llm_of_their_params() -> None:
    params = '{"provider": "groq", "model": "openai/gpt-oss-20b"}'
    with throwaway_database() as engine:
        migrate(engine, f"{ATTEMPT_LLM_REVISION}-1")
        with engine.begin() as connection:
            for job_id, job_type in ((1, "questionnaire"), (2, "emotions")):
                connection.execute(
                    text(
                        "INSERT INTO jobs (id, type, params, status)"
                        " VALUES (:id, :type, :params, 'stopped')"
                    ),
                    {"id": job_id, "type": job_type, "params": params},
                )
                connection.execute(
                    text(
                        "INSERT INTO job_attempts (job_id, attempt, queued_at)"
                        " VALUES (:id, 1, now()), (:id, 2, now())"
                    ),
                    {"id": job_id},
                )
        migrate(engine, ATTEMPT_LLM_REVISION)
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    "SELECT job_id, attempt, llm_provider, llm_model FROM job_attempts"
                    " ORDER BY job_id, attempt"
                )
            ).all()
        migrate_down(engine, f"{ATTEMPT_LLM_REVISION}-1")

    assert rows == [
        (1, 1, "groq", "openai/gpt-oss-20b"),
        (1, 2, "groq", "openai/gpt-oss-20b"),
        (2, 1, None, None),
        (2, 2, None, None),
    ]
