from collections.abc import Generator
from contextlib import contextmanager

import duckdb

from src.config import settings


@contextmanager
def connection() -> Generator[duckdb.DuckDBPyConnection]:
    """Open a DuckDB connection for streaming reads over CSV and Parquet files, and close it after.

    Configured for out-of-core work: large sorts spill to settings.duckdb_temp_dir
    instead of exhausting memory.
    """
    settings.duckdb_temp_dir.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(
        config={
            "memory_limit": settings.duckdb_memory_limit,
            "temp_directory": str(settings.duckdb_temp_dir),
        }
    )
    try:
        yield conn
    finally:
        conn.close()
