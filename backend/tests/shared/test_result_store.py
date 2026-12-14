import os
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError

from src.datasets.ingestion import build_dataset
from src.datasets.mapping_loader import load_mapping
from src.datasets.parquet_dao import ParquetDAO
from src.shared.batch_source import AuthorBatchSource, PostBatchSource
from src.shared.pipeline import run_pipeline
from src.shared.result_store import (
    ParquetResultStore,
    RunMetadataMismatchError,
    StoredResults,
    read_run_metadata,
)
from src.shared.types import Batch, BatchResult, RunMetadata, RunSummary

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"
POST_RUN = RunMetadata(
    dataset_id="sample-v1", batch_unit="POST", batch_size=1, processor_id="echo-v1"
)
AUTHOR_RUN = RunMetadata(
    dataset_id="sample-v1",
    batch_unit="AUTHOR",
    batch_size=1,
    authors_per_batch=1,
    processor_id="echo-v1",
)
TABLE = pa.table({"post_seq": [0, 1], "score": [0.5, 0.9]})
LEFTOVER_HEX = "0" * 32


def _names(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.iterdir())


def _echo(batch: Batch) -> BatchResult:
    return BatchResult(index=batch.index, table=batch.table)


def test_new_run_writes_metadata_that_a_new_store_accepts(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"

    ParquetResultStore(run_dir, AUTHOR_RUN)
    ParquetResultStore(run_dir, AUTHOR_RUN)

    assert _names(run_dir) == ["metadata.json"]
    assert RunMetadata.model_validate_json((run_dir / "metadata.json").read_bytes()) == AUTHOR_RUN


@pytest.mark.parametrize(
    "change",
    [
        {"dataset_id": "sample-v2"},
        {"batch_unit": "POST", "authors_per_batch": None},
        {"batch_size": 2},
        {"authors_per_batch": 2},
        {"processor_id": "echo-v2"},
        {"config": {"params": {"threshold": 0.9}}},
    ],
)
def test_store_rejects_a_run_directory_with_other_metadata(
    tmp_path: Path, change: dict[str, object]
) -> None:
    ParquetResultStore(tmp_path, AUTHOR_RUN)
    leftover = tmp_path / f"part-00001.parquet.{LEFTOVER_HEX}.tmp"
    leftover.write_bytes(b"partial")
    other = RunMetadata.model_validate(AUTHOR_RUN.model_dump() | change)

    with pytest.raises(RunMetadataMismatchError, match="belongs to another run"):
        ParquetResultStore(tmp_path, other)

    assert leftover.is_file()


def test_store_rejects_corrupted_metadata(tmp_path: Path) -> None:
    (tmp_path / "metadata.json").write_text('{"dataset_id": "sample-v1"')
    leftover = tmp_path / f"part-00001.parquet.{LEFTOVER_HEX}.tmp"
    leftover.write_bytes(b"partial")

    with pytest.raises(ValidationError):
        ParquetResultStore(tmp_path, POST_RUN)

    assert leftover.is_file()


@pytest.mark.parametrize(
    "name", ["part-00000.parquet", "notes.txt", "part-00000.parquet.tmp", "other.tmp"]
)
def test_store_rejects_files_without_metadata(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_bytes(b"")

    with pytest.raises(ValueError, match="no metadata.json") as raised:
        ParquetResultStore(tmp_path, POST_RUN)

    assert not isinstance(raised.value, RunMetadataMismatchError)
    assert not (tmp_path / "metadata.json").exists()


def test_store_starts_a_run_where_only_its_own_temporary_files_are_left(tmp_path: Path) -> None:
    (tmp_path / f"metadata.json.{LEFTOVER_HEX}.tmp").write_bytes(b"partial")

    ParquetResultStore(tmp_path, POST_RUN)

    assert (tmp_path / "metadata.json").is_file()


def test_save_publishes_a_readable_part_file(tmp_path: Path) -> None:
    store = ParquetResultStore(tmp_path, POST_RUN)
    assert not store.is_complete(3)

    store.save(BatchResult(index=3, table=TABLE))

    assert store.is_complete(3)
    assert not store.is_complete(4)
    assert pq.read_table(tmp_path / "part-00003.parquet").equals(TABLE)
    assert _names(tmp_path) == ["metadata.json", "part-00003.parquet"]


def test_save_completes_a_batch_with_an_empty_result(tmp_path: Path) -> None:
    store = ParquetResultStore(tmp_path, POST_RUN)
    empty = TABLE.slice(0, 0)

    store.save(BatchResult(index=0, table=empty))

    assert store.is_complete(0)
    assert pq.read_table(tmp_path / "part-00000.parquet").equals(empty)


def test_save_rejects_a_batch_that_already_has_a_result(tmp_path: Path) -> None:
    store = ParquetResultStore(tmp_path, POST_RUN)
    store.save(BatchResult(index=0, table=TABLE))

    with pytest.raises(FileExistsError, match="batch 0"):
        store.save(BatchResult(index=0, table=TABLE.slice(0, 1)))

    assert pq.read_table(tmp_path / "part-00000.parquet").equals(TABLE)


def test_failed_write_leaves_no_checkpoint_or_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ParquetResultStore(tmp_path, POST_RUN)
    names_while_writing: list[str] = []

    def failing_write(table: pa.Table, where: object) -> None:
        names_while_writing.extend(_names(tmp_path))
        raise OSError("disk full")

    monkeypatch.setattr(pq, "write_table", failing_write)

    with pytest.raises(OSError, match="disk full"):
        store.save(BatchResult(index=0, table=TABLE))

    temporary = [name for name in names_while_writing if name != "metadata.json"]
    assert len(temporary) == 1
    assert re.fullmatch(r"part-00000\.parquet\.[0-9a-f]{32}\.tmp", temporary[0])
    assert _names(tmp_path) == ["metadata.json"]
    assert not store.is_complete(0)


def test_failed_publish_leaves_no_checkpoint_and_a_new_store_can_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ParquetResultStore(tmp_path, POST_RUN)

    def failing_replace(src: object, dst: object) -> None:
        raise OSError("rename failed")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", failing_replace)
        with pytest.raises(OSError, match="rename failed"):
            store.save(BatchResult(index=0, table=TABLE))

    assert _names(tmp_path) == ["metadata.json"]
    fresh = ParquetResultStore(tmp_path, POST_RUN)
    assert not fresh.is_complete(0)
    fresh.save(BatchResult(index=0, table=TABLE))
    assert fresh.is_complete(0)


def test_orphan_temporary_file_is_not_a_completed_result(tmp_path: Path) -> None:
    store = ParquetResultStore(tmp_path, POST_RUN)
    (tmp_path / f"part-00002.parquet.{LEFTOVER_HEX}.tmp").write_bytes(b"partial")

    assert not store.is_complete(2)


def test_reopening_a_run_removes_only_its_temporary_files(tmp_path: Path) -> None:
    ParquetResultStore(tmp_path, POST_RUN).save(BatchResult(index=0, table=TABLE))
    for name in [
        f"part-00002.parquet.{LEFTOVER_HEX}.tmp",
        f"metadata.json.{LEFTOVER_HEX}.tmp",
        "part-00003.parquet.tmp",
        "notes.txt",
    ]:
        (tmp_path / name).write_bytes(b"partial")

    store = ParquetResultStore(tmp_path, POST_RUN)

    assert _names(tmp_path) == [
        "metadata.json",
        "notes.txt",
        "part-00000.parquet",
        "part-00003.parquet.tmp",
    ]
    assert store.is_complete(0)
    assert pq.read_table(tmp_path / "part-00000.parquet").equals(TABLE)


def test_new_store_resumes_noncontiguous_indexes(tmp_path: Path) -> None:
    batches = [Batch(index=index, table=TABLE) for index in (0, 2, 5)]

    def failing_on_two(batch: Batch) -> BatchResult:
        if batch.index == 2:
            raise RuntimeError("processor failed")
        return _echo(batch)

    with pytest.raises(RuntimeError, match="processor failed"):
        run_pipeline(batches, failing_on_two, ParquetResultStore(tmp_path, POST_RUN))

    summary = run_pipeline(batches, _echo, ParquetResultStore(tmp_path, POST_RUN))

    assert summary == RunSummary(processed=2, skipped=1)
    assert _names(tmp_path) == [
        "metadata.json",
        "part-00000.parquet",
        "part-00002.parquet",
        "part-00005.parquet",
    ]


@pytest.fixture
def dataset_dir(tmp_path: Path) -> Path:
    dataset_dir = tmp_path / "dataset"
    mapping = load_mapping(FIXTURES / "mapping.json")
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", mapping, dataset_dir)
    return dataset_dir


@pytest.mark.parametrize(
    ("metadata", "batches_of", "indexes"),
    [
        (POST_RUN, lambda dao: PostBatchSource(dao).iter_batches(), [0, 1, 2]),
        # a3 (author_seq 2) has no kept posts, so the AUTHOR run has no batch 2.
        (AUTHOR_RUN, lambda dao: AuthorBatchSource(dao, 1).iter_batches(), [0, 1]),
    ],
    ids=["post", "author"],
)
def test_new_store_resumes_an_interrupted_run_over_a_real_dataset(
    tmp_path: Path,
    dataset_dir: Path,
    metadata: RunMetadata,
    batches_of: Callable[[ParquetDAO], Iterator[Batch]],
    indexes: list[int],
) -> None:
    dao = ParquetDAO(dataset_dir, batch_size=metadata.batch_size)
    run_dir = tmp_path / "run"
    interrupted: list[Batch] = []
    resumed: list[Batch] = []

    def failing_on_second_batch(batch: Batch) -> BatchResult:
        interrupted.append(batch)
        if len(interrupted) == 2:
            raise RuntimeError("processor failed")
        return _echo(batch)

    def recording_echo(batch: Batch) -> BatchResult:
        resumed.append(batch)
        return _echo(batch)

    with pytest.raises(RuntimeError, match="processor failed"):
        run_pipeline(
            batches_of(dao), failing_on_second_batch, ParquetResultStore(run_dir, metadata)
        )

    summary = run_pipeline(batches_of(dao), recording_echo, ParquetResultStore(run_dir, metadata))

    assert summary == RunSummary(processed=len(indexes) - 1, skipped=1)
    assert [batch.index for batch in interrupted] == indexes[:2]
    assert [batch.index for batch in resumed] == indexes[1:]
    assert resumed[0].table.equals(interrupted[1].table)
    assert sorted(path.name for path in run_dir.glob("part-*.parquet")) == [
        f"part-{index:05d}.parquet" for index in indexes
    ]
    for batch in resumed:
        assert pq.read_table(run_dir / f"part-{batch.index:05d}.parquet").equals(batch.table)


def test_read_run_metadata_returns_what_the_store_saved(tmp_path: Path) -> None:
    ParquetResultStore(tmp_path, POST_RUN)

    assert read_run_metadata(tmp_path) == POST_RUN


@pytest.mark.parametrize("files", [[], ["part-00000.parquet"]])
def test_read_run_metadata_is_none_where_no_run_started(tmp_path: Path, files: list[str]) -> None:
    for name in files:
        (tmp_path / name).write_bytes(b"")

    assert read_run_metadata(tmp_path) is None
    assert read_run_metadata(tmp_path / "missing") is None


def test_read_run_metadata_rejects_corrupted_metadata(tmp_path: Path) -> None:
    (tmp_path / "metadata.json").write_text('{"dataset_id": ')

    with pytest.raises(ValidationError):
        read_run_metadata(tmp_path)


def _save_scores(run_dir: Path, scores_by_index: dict[int, list[float]]) -> None:
    store = ParquetResultStore(run_dir, POST_RUN)
    for index, scores in scores_by_index.items():
        store.save(BatchResult(index=index, table=pa.table({"score": scores})))


def test_stored_results_come_in_batch_order_past_five_digits(tmp_path: Path) -> None:
    _save_scores(tmp_path, {100_000: [0.4], 99_999: [0.2, 0.3], 7: [0.1]})

    tables = list(StoredResults(tmp_path).iter_tables())

    assert [table["score"].to_pylist() for table in tables] == [[0.1], [0.2, 0.3], [0.4]]


def test_stored_results_give_the_schema_and_row_count_without_reading_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _save_scores(tmp_path, {0: [0.1, 0.2], 1: [], 2: [0.3]})

    def failing_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("rows were read")

    monkeypatch.setattr(pq, "ParquetFile", failing_read)
    monkeypatch.setattr(pq, "read_table", failing_read)
    results = StoredResults(tmp_path)

    assert results.schema == pa.schema([("score", pa.float64())])
    assert results.count_rows() == 3


def test_stored_results_are_read_one_file_at_a_time(tmp_path: Path) -> None:
    _save_scores(tmp_path, {0: [0.1], 1: [0.2]})
    (tmp_path / "part-00001.parquet").write_bytes(b"not parquet")

    tables = StoredResults(tmp_path).iter_tables()

    assert next(tables)["score"].to_pylist() == [0.1]
    with pytest.raises(pa.ArrowInvalid):
        next(tables)


def test_reading_stored_results_leaves_the_run_directory_as_it_was(tmp_path: Path) -> None:
    _save_scores(tmp_path, {0: [0.1]})
    (tmp_path / f"part-00001.parquet.{LEFTOVER_HEX}.tmp").write_bytes(b"partial")
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}

    results = StoredResults(tmp_path)
    assert len(list(results.iter_tables())) == 1

    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_a_directory_without_results_has_no_stored_results(tmp_path: Path) -> None:
    ParquetResultStore(tmp_path, POST_RUN)

    with pytest.raises(FileNotFoundError, match="no saved results"):
        StoredResults(tmp_path)
