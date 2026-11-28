from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from src.clients.postgres import Base, engine
from src.db_models import import_all_models

config = context.config

import_all_models()


def run_migrations(connection: Connection) -> None:
    """Run the pending migrations over an open connection."""
    context.configure(
        connection=connection, target_metadata=Base.metadata, compare_server_default=True
    )
    with context.begin_transaction():
        context.run_migrations()


# Tests pass their own connection to migrate a throwaway database.
test_connection = config.attributes.get("connection")
if test_connection is None:
    if config.config_file_name is not None:
        # CLI runs only: fileConfig replaces the root logger's handlers, which would
        # remove pytest's log capture for every test after the migration test.
        fileConfig(config.config_file_name)
    with engine.connect() as connection:
        run_migrations(connection)
else:
    run_migrations(test_connection)
