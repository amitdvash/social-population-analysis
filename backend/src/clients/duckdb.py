import logging
import shutil
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import duckdb
from filelock import FileLock, Timeout

from src.config import settings

logger = logging.getLogger(__name__)

_FOLDER_PREFIX = "connection_"


@contextmanager
def connection() -> Generator[duckdb.DuckDBPyConnection]:
    """Open a DuckDB connection for streaming reads over CSV and Parquet files, and close it after.

    Configured for out-of-core work: large sorts spill to a folder of the connection's own
    under settings.duckdb_temp_dir instead of exhausting memory. The session time zone is
    pinned to UTC so that parsing a timezone-naive timestamp string never depends on the
    host machine's own timezone (DuckDB otherwise defaults to the OS-configured zone).
    """
    with _temp_folder() as folder:
        conn = duckdb.connect(
            config={
                "memory_limit": settings.duckdb_memory_limit,
                "temp_directory": str(folder),
            }
        )
        try:
            conn.execute("SET TimeZone='UTC'")
            yield conn
        finally:
            conn.close()


def quote_literal(value: str) -> str:
    """Escape a string for safe interpolation as a SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


@contextmanager
def _temp_folder() -> Generator[Path]:
    """A new temporary folder, locked while in use and deleted after.

    DuckDB names its temporary files by process id, which repeats between containers, so
    connections that shared a folder could write the same file.
    """
    settings.duckdb_temp_dir.mkdir(parents=True, exist_ok=True)
    folder = settings.duckdb_temp_dir / f"{_FOLDER_PREFIX}{uuid4().hex}"
    in_use = _in_use_lock(folder)
    # Without this lock, a sweep could take the new in-use lock before its owner does.
    with FileLock(settings.duckdb_temp_dir / "sweep.lock"):
        _delete_abandoned_folders()
        in_use.acquire()
        folder.mkdir()
    try:
        yield folder
    finally:
        # Never take the sweep lock here: garbage collection can close an abandoned stream
        # at any point, including while this same thread is waiting for that lock.
        _delete_folder(folder, in_use)


def _in_use_lock(folder: Path) -> FileLock:
    """Held as long as the connection is open; the OS releases it if the process dies."""
    # Beside the folder, not in it, so that the folder can be deleted while locked.
    # Not thread-local: a stream may be closed on another thread than the one that opened it.
    return FileLock(folder.with_suffix(".lock"), thread_local=False)


def _delete_abandoned_folders() -> None:
    # A crash can leave a folder, its lock file or both; they share a stem.
    for name in {path.stem for path in settings.duckdb_temp_dir.glob(f"{_FOLDER_PREFIX}*")}:
        folder = settings.duckdb_temp_dir / name
        in_use = _in_use_lock(folder)
        try:
            in_use.acquire(blocking=False)
        except Timeout:
            continue
        except OSError:
            logger.warning("Could not check DuckDB temporary folder %s", folder, exc_info=True)
            continue
        _delete_folder(folder, in_use)


def _delete_folder(folder: Path, in_use: FileLock) -> None:
    """Delete a folder whose lock the caller holds, then the lock.

    A failure is only logged: the next connection tries again.
    """
    try:
        try:
            if folder.exists():
                shutil.rmtree(folder)
        finally:
            # Released before its file is deleted: Windows cannot delete an open file.
            in_use.release()
        Path(in_use.lock_file).unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not delete DuckDB temporary folder %s", folder, exc_info=True)
