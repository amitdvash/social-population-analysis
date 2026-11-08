from collections.abc import Iterator

import pyarrow as pa
import pytest

from src.shared.pipeline import run_pipeline
from src.shared.types import Batch, BatchResult, RunSummary


class InMemoryResultStore:
    """Keeps saved results in a dict; preset indexes count as already complete."""

    def __init__(self, completed: set[int] | None = None) -> None:
        self.completed = set(completed or ())
        self.saved: dict[int, BatchResult] = {}

    def is_complete(self, index: int) -> bool:
        return index in self.completed or index in self.saved

    def save(self, result: BatchResult) -> None:
        self.saved[result.index] = result


def _batches(count: int) -> list[Batch]:
    return [Batch(index=i, table=pa.table({"post_seq": [i]})) for i in range(count)]


def _result_for(batch: Batch) -> BatchResult:
    return BatchResult(index=batch.index, table=batch.table)


def test_run_pipeline_processes_every_batch_in_order() -> None:
    store = InMemoryResultStore()

    summary = run_pipeline(_batches(3), _result_for, store)

    assert list(store.saved) == [0, 1, 2]
    assert summary == RunSummary(processed=3, skipped=0)


def test_run_pipeline_is_sequential_and_lazy() -> None:
    events: list[str] = []

    def source() -> Iterator[Batch]:
        for batch in _batches(2):
            events.append(f"pull {batch.index}")
            yield batch

    def process(batch: Batch) -> BatchResult:
        events.append(f"process {batch.index}")
        return _result_for(batch)

    class RecordingStore(InMemoryResultStore):
        def save(self, result: BatchResult) -> None:
            events.append(f"save {result.index}")
            super().save(result)

    run_pipeline(source(), process, RecordingStore())

    assert events == ["pull 0", "process 0", "save 0", "pull 1", "process 1", "save 1"]


def test_run_pipeline_skips_completed_batches() -> None:
    store = InMemoryResultStore(completed={1})
    seen: list[int] = []

    def process(batch: Batch) -> BatchResult:
        seen.append(batch.index)
        return _result_for(batch)

    summary = run_pipeline(_batches(3), process, store)

    assert seen == [0, 2]
    assert list(store.saved) == [0, 2]
    assert summary == RunSummary(processed=2, skipped=1)


def test_run_pipeline_resumes_after_a_failure() -> None:
    store = InMemoryResultStore()
    seen: list[int] = []

    def failing_on_one(batch: Batch) -> BatchResult:
        seen.append(batch.index)
        if batch.index == 1:
            raise RuntimeError("processor failed")
        return _result_for(batch)

    with pytest.raises(RuntimeError, match="processor failed"):
        run_pipeline(_batches(3), failing_on_one, store)

    assert seen == [0, 1]
    assert list(store.saved) == [0]

    summary = run_pipeline(_batches(3), _result_for, store)

    assert list(store.saved) == [0, 1, 2]
    assert summary == RunSummary(processed=2, skipped=1)


def test_run_pipeline_rejects_a_result_for_another_batch() -> None:
    store = InMemoryResultStore()

    def wrong_index(batch: Batch) -> BatchResult:
        return BatchResult(index=7, table=batch.table)

    with pytest.raises(ValueError, match="expected 0"):
        run_pipeline(_batches(1), wrong_index, store)

    assert store.saved == {}


def test_run_pipeline_propagates_store_errors() -> None:
    class FailingStore(InMemoryResultStore):
        def save(self, result: BatchResult) -> None:
            raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        run_pipeline(_batches(1), _result_for, FailingStore())


def test_run_pipeline_propagates_source_errors() -> None:
    store = InMemoryResultStore()

    def failing_source() -> Iterator[Batch]:
        yield from _batches(1)
        raise OSError("read failed")

    with pytest.raises(OSError, match="read failed"):
        run_pipeline(failing_source(), _result_for, store)

    assert list(store.saved) == [0]


def test_run_pipeline_on_empty_source_returns_zero_summary() -> None:
    summary = run_pipeline([], _result_for, InMemoryResultStore())

    assert summary == RunSummary(processed=0, skipped=0)
