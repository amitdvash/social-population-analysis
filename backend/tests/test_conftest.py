from sqlalchemy import Engine, text

from tests.conftest import rolled_back_session


def table_exists(engine: Engine, name: str) -> bool:
    with engine.connect() as connection:
        return connection.scalar(text("SELECT to_regclass(:name)"), {"name": name}) is not None


def test_rolled_back_session_discards_committed_work(migrated_engine: Engine) -> None:
    with rolled_back_session(migrated_engine) as session:
        session.execute(text("CREATE TABLE isolation_check (id int)"))
        session.execute(text("INSERT INTO isolation_check VALUES (1)"))
        session.commit()
        assert session.scalar(text("SELECT count(*) FROM isolation_check")) == 1

    assert not table_exists(migrated_engine, "isolation_check")


def test_rolled_back_session_keeps_working_after_a_rollback(migrated_engine: Engine) -> None:
    with rolled_back_session(migrated_engine) as session:
        session.execute(text("CREATE TABLE isolation_check (id int)"))
        session.commit()
        session.execute(text("INSERT INTO isolation_check VALUES (1)"))
        session.rollback()

        assert session.scalar(text("SELECT count(*) FROM isolation_check")) == 0
