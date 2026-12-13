from collections.abc import Iterator
from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.clients import postgres
from src.config import Environment, Settings, settings
from tests.db import superuser_url


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> Engine:
    # StaticPool keeps one connection, so the in-memory database outlives each session.
    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE items (name TEXT)"))
    monkeypatch.setattr(postgres, "SessionLocal", sessionmaker(engine))
    return engine


def count_items(engine: Engine) -> int | None:
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM items")).scalar()


def test_session_scope_commits_on_success(engine: Engine) -> None:
    with postgres.session_scope() as session:
        session.execute(text("INSERT INTO items VALUES ('a')"))

    assert count_items(engine) == 1


def test_session_scope_rolls_back_on_error(engine: Engine) -> None:
    with pytest.raises(RuntimeError), postgres.session_scope() as session:
        session.execute(text("INSERT INTO items VALUES ('a')"))
        raise RuntimeError

    assert count_items(engine) == 0


def as_superuser(config: Settings) -> Settings:
    superuser = superuser_url()
    return config.model_copy(
        update={
            "postgres_app_user": superuser.username,
            "postgres_app_password": SecretStr(str(superuser.password)),
        }
    )


def current_user(config: Settings) -> str | None:
    engine = postgres.create_database_engine(config)
    try:
        with engine.connect() as connection:
            return connection.scalar(text("SELECT current_user"))
    finally:
        engine.dispose()


production = settings.model_copy(update={"environment": Environment.PRODUCTION})


def test_production_refuses_to_connect_as_a_superuser() -> None:
    with pytest.raises(RuntimeError, match="is a superuser"):
        current_user(as_superuser(production))


@pytest.fixture
def role_granted(request: pytest.FixtureRequest) -> Iterator[Settings]:
    """A login role granted the role named by the test's parameter; dropped afterwards."""
    granted: str = request.param
    name, password = f"test_{uuid4().hex}", uuid4().hex
    superuser_group = f"test_superusers_{uuid4().hex}"
    admin = create_engine(superuser_url(), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f"CREATE ROLE {name} LOGIN PASSWORD '{password}'"))
            if granted == "a superuser role":
                connection.execute(text(f"CREATE ROLE {superuser_group} SUPERUSER"))
                # Usable only through SET ROLE, so its powers are not inherited.
                connection.execute(text(f"GRANT {superuser_group} TO {name} WITH INHERIT FALSE"))
            else:
                connection.execute(text(f"GRANT {granted} TO {name}"))
        yield production.model_copy(
            update={"postgres_app_user": name, "postgres_app_password": SecretStr(password)}
        )
    finally:
        with admin.connect() as connection:
            connection.execute(text(f"DROP ROLE IF EXISTS {name}"))
            connection.execute(text(f"DROP ROLE IF EXISTS {superuser_group}"))
        admin.dispose()


@pytest.mark.parametrize(
    "role_granted",
    [
        "pg_execute_server_program",
        "pg_read_server_files",
        "pg_write_server_files",
        "a superuser role",
    ],
    indirect=True,
)
def test_production_refuses_a_member_of_a_role_with_server_powers(role_granted: Settings) -> None:
    with pytest.raises(RuntimeError, match="member of a superuser role"):
        current_user(role_granted)


def test_production_connects_as_the_app_role() -> None:
    assert current_user(production) == settings.postgres_app_user


def test_development_allows_a_superuser() -> None:
    development = settings.model_copy(update={"environment": Environment.DEVELOPMENT})

    assert current_user(as_superuser(development)) == superuser_url().username
