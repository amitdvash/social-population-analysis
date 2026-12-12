from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Engine, MetaData, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from src.config import Environment, Settings, settings

# A superuser role, or a predefined role that runs programs or reads and writes files on
# the server. 'MEMBER' counts inherited membership and membership usable only through SET
# ROLE, and is true for every role when current_user is itself a superuser.
SERVER_POWERS_QUERY = """
SELECT EXISTS (
    SELECT FROM pg_roles
    WHERE (
        rolsuper
        OR rolname IN ('pg_execute_server_program', 'pg_read_server_files', 'pg_write_server_files')
    )
    AND pg_has_role(current_user, oid, 'MEMBER')
)
"""


def refuse_superuser(dbapi_connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
    """Raise RuntimeError if the connection's role has, or can take, server powers."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(SERVER_POWERS_QUERY)
        row = cursor.fetchone()
    finally:
        cursor.close()
        dbapi_connection.rollback()
    if row is not None and row[0]:
        raise RuntimeError(
            "The Postgres role is a superuser, or a member of a superuser role or of "
            "pg_execute_server_program, pg_read_server_files or pg_write_server_files; set "
            "POSTGRES_APP_USER to the app's own role (infra/README.md)"
        )


def create_database_engine(config: Settings) -> Engine:
    """Engine for the app's database; in production it refuses to run as a superuser."""
    engine = create_engine(config.database_url, pool_pre_ping=True)
    # These roles can run shell commands on the database host (COPY ... TO PROGRAM) or
    # read its files.
    # Alembic uses this engine, so the api stops before migrating, and a worker's first job
    # fails before touching data.
    if config.environment is Environment.PRODUCTION:
        event.listen(engine, "first_connect", refuse_superuser)
    return engine


engine = create_database_engine(settings)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


# Fixed constraint names, so a later migration can drop or alter a constraint by name
# instead of guessing the name Postgres generated.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def get_db() -> Generator[Session]:
    """Yield a session for one request and close it afterwards."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Generator[Session]:
    """Provide a session that commits on success and rolls back on error."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
