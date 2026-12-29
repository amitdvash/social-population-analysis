import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import duckdb
import pytest
from filelock import FileLock

from src.clients import duckdb as duckdb_client
from src.config import settings

BACKEND_DIR = Path(__file__).parents[2]
SPILL_MEMORY_LIMIT = "50MB"
SPILL_ROWS = 1_000_000
SPILLING_QUERY = (
    f"SELECT i, repeat(md5(i::VARCHAR), 4) AS s FROM range({SPILL_ROWS}) t(i) ORDER BY s"
)

# Both processes hold an open connection before either one starts to spill.
SPILL_SCRIPT = """
from src.clients import duckdb as duckdb_client
from tests.clients.test_duckdb import read_spilling_query

with duckdb_client.connection() as conn:
    print("open", flush=True)
    input()
    print(read_spilling_query(conn), flush=True)
"""

HOLD_SCRIPT = """
from src.clients import duckdb as duckdb_client

with duckdb_client.connection():
    print("open", flush=True)
    input()
"""


@pytest.fixture
def temp_dir(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(settings, "duckdb_memory_limit", SPILL_MEMORY_LIMIT)
    return settings.duckdb_temp_dir


def read_spilling_query(conn: duckdb.DuckDBPyConnection) -> int:
    """Read a sort larger than the memory limit to its end, and return its row count."""
    folder = _folder_of(conn)
    conn.execute("SET threads = 1")  # DuckDB needs more memory for every thread.
    result = conn.execute(SPILLING_QUERY)
    rows = len(result.fetchmany(1))
    assert any(folder.glob("duckdb_temp_*")), "the query did not spill"
    while batch := result.fetchmany(50_000):
        rows += len(batch)
    return rows


def _folder_of(conn: duckdb.DuckDBPyConnection) -> Path:
    row = conn.execute("SELECT current_setting('temp_directory')").fetchone()
    assert row is not None
    return Path(row[0])


def _connection_files(temp_dir: Path) -> list[Path]:
    """The connections' folders and the lock file of each one, sorted."""
    return sorted(temp_dir.glob("connection_*"))


def _start(script: str, data_dir: Path, prefix: tuple[str, ...] = ()) -> subprocess.Popen[str]:
    """Run a script in a process of its own, and return once its connection is open."""
    process = subprocess.Popen(
        [*prefix, sys.executable, "-c", script],
        cwd=BACKEND_DIR,
        env={
            **os.environ,
            "DATA_DIR": str(data_dir),
            "DUCKDB_MEMORY_LIMIT": SPILL_MEMORY_LIMIT,
        },
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    if process.stdout.readline() != "open\n":
        pytest.fail(process.communicate()[1])
    return process


def test_connection_pins_session_to_utc() -> None:
    # DuckDB otherwise defaults to the host OS's own timezone, which would make a
    # timezone-naive timestamp parse differently depending on which machine ingests
    # the same file.
    with duckdb_client.connection() as conn:
        row = conn.execute("SELECT current_setting('TimeZone')").fetchone()

    assert row is not None
    assert row[0] == "UTC"


def test_processes_with_the_same_id_both_finish_a_spilling_query(data_dir: Path) -> None:
    # Each process is number 1 of its own namespace, like the main process of a container.
    namespace = ("unshare", "--user", "--map-root-user", "--pid", "--fork", "--kill-child")
    if (
        shutil.which("unshare") is None
        or subprocess.run([*namespace, "true"], capture_output=True).returncode != 0
    ):
        pytest.skip("this machine does not let the tests create a process id namespace (unshare)")

    processes = [_start(SPILL_SCRIPT, data_dir, namespace) for _ in range(2)]
    for process in processes:
        assert process.stdin is not None
        process.stdin.write("\n")
        process.stdin.flush()
    results = [(*process.communicate(timeout=60), process.returncode) for process in processes]

    # The return code matters: a process that reads the other's file may crash without a message.
    assert results == [(f"{SPILL_ROWS}\n", "", 0)] * 2


def test_open_connections_spill_to_folders_of_their_own(temp_dir: Path) -> None:
    with duckdb_client.connection() as first, duckdb_client.connection() as second:
        assert _folder_of(first) != _folder_of(second)
        assert read_spilling_query(first) == SPILL_ROWS
        assert read_spilling_query(second) == SPILL_ROWS


def test_folder_is_deleted_when_the_connection_closes(temp_dir: Path) -> None:
    with duckdb_client.connection() as conn:
        conn.execute("SET threads = 1")
        conn.execute(SPILLING_QUERY).fetchmany(1)
        assert _folder_of(conn) in _connection_files(temp_dir)

    assert _connection_files(temp_dir) == []


def test_folder_is_deleted_after_an_error(temp_dir: Path) -> None:
    with pytest.raises(duckdb.Error), duckdb_client.connection() as conn:
        conn.execute("SELECT * FROM missing_table")

    assert _connection_files(temp_dir) == []


def test_folder_is_deleted_when_the_connection_does_not_open(
    temp_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "duckdb_memory_limit", "not a size")

    with pytest.raises(duckdb.Error), duckdb_client.connection():
        pass

    assert _connection_files(temp_dir) == []


def test_folder_is_deleted_when_another_thread_closes_the_connection(temp_dir: Path) -> None:
    connection = duckdb_client.connection()
    connection.__enter__()
    thread = threading.Thread(target=connection.__exit__, args=(None, None, None))
    thread.start()
    thread.join()

    assert _connection_files(temp_dir) == []


def test_connection_closes_while_its_thread_holds_the_sweep_lock(temp_dir: Path) -> None:
    # Garbage collection of an abandoned stream can close it in the middle of a sweep.
    connection = duckdb_client.connection()
    connection.__enter__()
    with FileLock(temp_dir / "sweep.lock", blocking=False):
        connection.__exit__(None, None, None)

    assert _connection_files(temp_dir) == []


def test_next_connection_deletes_the_folder_of_a_killed_process(temp_dir: Path) -> None:
    process = _start(HOLD_SCRIPT, settings.data_dir)
    [folder, lock_file] = _connection_files(temp_dir)

    with duckdb_client.connection():
        assert folder.exists(), "the folder of a live connection was deleted"

    process.kill()
    process.communicate()
    with duckdb_client.connection():
        assert not folder.exists()
        assert not lock_file.exists()


def test_connection_opens_when_an_abandoned_folder_cannot_be_deleted(
    temp_dir: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    abandoned = temp_dir / "connection_abandoned"
    abandoned.mkdir(parents=True)

    def fail(path: Path) -> None:
        raise PermissionError(f"cannot delete {path}")

    monkeypatch.setattr(shutil, "rmtree", fail)
    with caplog.at_level(logging.WARNING), duckdb_client.connection() as conn:
        assert conn.execute("SELECT 1").fetchone() == (1,)

    assert str(abandoned) in caplog.text


def test_quote_literal_escapes_single_quotes() -> None:
    assert duckdb_client.quote_literal("O'Brien") == "'O''Brien'"
