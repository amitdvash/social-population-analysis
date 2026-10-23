import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.clients import postgres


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
