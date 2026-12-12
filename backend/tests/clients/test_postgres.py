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
    with pytest.raises(RuntimeError, match="as a superuser"):
        current_user(as_superuser(production))


def test_production_connects_as_the_app_role() -> None:
    assert current_user(production) == settings.postgres_app_user


def test_development_allows_a_superuser() -> None:
    development = settings.model_copy(update={"environment": Environment.DEVELOPMENT})

    assert current_user(as_superuser(development)) == superuser_url().username
