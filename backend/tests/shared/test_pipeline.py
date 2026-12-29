import signal
import threading
from collections.abc import Iterator
from typing import Any

import pyarrow as pa
import pytest

from src.exceptions import RunStoppingError
from src.shared import pipeline
from src.shared.pipeline import run_pipeline
from src.shared.types import Batch, BatchResult, RunSummary
from tests.shared.conftest import InMemoryResultStore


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


def test_run_pipeline_reports_every_batch_done_including_skipped_ones() -> None:
    store = InMemoryResultStore(completed={1})
    done: list[tuple[int, list[int]]] = []

    run_pipeline(
        _batches(3), _result_for, store, lambda count: done.append((count, list(store.saved)))
    )

    assert done == [(1, [0]), (2, [0]), (3, [0, 2])]


def test_run_pipeline_stops_before_the_next_batch_when_the_callback_raises() -> None:
    store = InMemoryResultStore()

    def stop(done: int) -> None:
        raise RuntimeError(f"stop after {done}")

    with pytest.raises(RuntimeError, match="stop after 1"):
        run_pipeline(_batches(3), _result_for, store, stop)

    assert list(store.saved) == [0]


@pytest.mark.parametrize(
    ("completed", "reported"), [(set[int](), [0]), ({0, 1}, [2]), ({0, 1, 2}, [])]
)
def test_run_pipeline_reports_once_when_the_first_batch_without_a_result_begins(
    completed: set[int], reported: list[int]
) -> None:
    store = InMemoryResultStore(completed=completed)
    calls: list[tuple[int, list[int]]] = []

    run_pipeline(
        _batches(4) if reported else _batches(3),
        _result_for,
        store,
        on_first_new_batch=lambda skipped: calls.append((skipped, list(store.saved))),
    )

    assert calls == [(skipped, []) for skipped in reported]


class QuotaError(RunStoppingError):
    code = "test_quota"


def test_run_pipeline_works_on_several_batches_at_once_and_never_reads_ahead() -> None:
    store = InMemoryResultStore()
    pulled: list[int] = []
    # Passes only if two batches are processed at the same time.
    together = threading.Barrier(2)

    def source() -> Iterator[Batch]:
        for batch in _batches(4):
            assert len(pulled) - len(store.saved) < 2
            pulled.append(batch.index)
            yield batch

    def process(batch: Batch) -> BatchResult:
        together.wait(timeout=10)
        return _result_for(batch)

    summary = run_pipeline(source(), process, store, max_in_flight=lambda: 2)

    assert sorted(store.saved) == [0, 1, 2, 3]
    assert summary == RunSummary(processed=4, skipped=0)


def test_a_refused_batch_does_not_cancel_the_others_in_flight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = InMemoryResultStore()
    all_started = threading.Barrier(3)
    is_refused = threading.Event()
    refusal_is_seen = threading.Event()
    started: list[int] = []
    done: list[int] = []

    def process(batch: Batch) -> BatchResult:
        started.append(batch.index)
        all_started.wait(timeout=10)
        if batch.index == 0:
            is_refused.set()
            raise QuotaError("used up")
        assert refusal_is_seen.wait(timeout=10)
        return _result_for(batch)

    real_wait = pipeline.wait

    def watched_wait(in_flight: list[Any], *args: Any) -> Any:
        if is_refused.is_set() and len(in_flight) == 2:
            refusal_is_seen.set()
        return real_wait(in_flight, *args)

    monkeypatch.setattr(pipeline, "wait", watched_wait)
    with pytest.raises(QuotaError):
        run_pipeline(_batches(6), process, store, done.append, max_in_flight=lambda: 3)

    assert sorted(started) == [0, 1, 2]
    assert sorted(store.saved) == [1, 2]
    assert done == [1, 2]

    # A resume sends only the refused batch and the ones that never started.
    resumed: list[int] = []

    def process_again(batch: Batch) -> BatchResult:
        resumed.append(batch.index)
        return _result_for(batch)

    run_pipeline(_batches(6), process_again, store, max_in_flight=lambda: 3)

    assert sorted(resumed) == [0, 3, 4, 5]
    assert sorted(store.saved) == [0, 1, 2, 3, 4, 5]


@pytest.mark.parametrize(
    ("errors", "raised"),
    [
        ([QuotaError("first"), QuotaError("second"), QuotaError("third")], QuotaError),
        ([QuotaError("first"), RuntimeError("a bug"), QuotaError("third")], RuntimeError),
    ],
)
def test_several_failures_at_once_raise_one_error_and_a_real_failure_wins(
    errors: list[Exception], raised: type[Exception]
) -> None:
    store = InMemoryResultStore()
    all_started = threading.Barrier(3)
    started: list[int] = []

    def process(batch: Batch) -> BatchResult:
        started.append(batch.index)
        all_started.wait(timeout=10)
        raise errors[batch.index]

    with pytest.raises(raised):
        run_pipeline(_batches(6), process, store, max_in_flight=lambda: 3)

    assert sorted(started) == [0, 1, 2]
    assert store.saved == {}


def test_a_callback_that_raises_abandons_the_batches_in_flight() -> None:
    store = InMemoryResultStore()
    both_started = threading.Barrier(2)
    test_is_over = threading.Event()

    def process(batch: Batch) -> BatchResult:
        both_started.wait(timeout=10)
        if batch.index == 1:
            test_is_over.wait(timeout=10)
        return _result_for(batch)

    def stop(done: int) -> None:
        raise RuntimeError("superseded")

    try:
        with pytest.raises(RuntimeError, match="superseded"):
            run_pipeline(_batches(3), process, store, stop, max_in_flight=lambda: 2)
        # Without waiting for batch 1, which cannot end yet.
        assert not test_is_over.is_set()
        assert list(store.saved) == [0]
    finally:
        test_is_over.set()


def test_a_callback_that_stops_the_run_lets_the_batches_in_flight_be_saved() -> None:
    store = InMemoryResultStore()
    all_started = threading.Barrier(3)
    is_stopped = threading.Event()
    started: list[int] = []
    done: list[int] = []

    def process(batch: Batch) -> BatchResult:
        started.append(batch.index)
        all_started.wait(timeout=10)
        if batch.index > 0:
            assert is_stopped.wait(timeout=10)
        return _result_for(batch)

    def stop(count: int) -> None:
        done.append(count)
        is_stopped.set()
        raise QuotaError("stopped")

    with pytest.raises(QuotaError):
        run_pipeline(_batches(6), process, store, stop, max_in_flight=lambda: 3)

    assert sorted(started) == [0, 1, 2]
    assert sorted(store.saved) == [0, 1, 2]
    assert done == [1, 2, 3]


@pytest.mark.parametrize("completed", [set[int](), {0}])
def test_a_stop_before_the_first_new_batch_starts_none(completed: set[int]) -> None:
    store = InMemoryResultStore(completed=completed)

    def stop(_: int) -> None:
        raise QuotaError("stopped")

    with pytest.raises(QuotaError):
        run_pipeline(_batches(3), _result_for, store, stop, stop)

    assert store.saved == {}


def test_a_timeout_interrupts_the_wait_for_a_batch() -> None:
    store = InMemoryResultStore()
    test_is_over = threading.Event()
    main_thread = threading.main_thread().ident
    assert main_thread is not None

    class TimedOut(Exception):
        """What RQ's signal handler raises, in the main thread."""

    def time_out(*_: object) -> None:
        raise TimedOut

    def process(batch: Batch) -> BatchResult:
        signal.pthread_kill(main_thread, signal.SIGUSR1)
        test_is_over.wait(timeout=10)
        return _result_for(batch)

    previous = signal.signal(signal.SIGUSR1, time_out)
    try:
        with pytest.raises(TimedOut):
            run_pipeline(_batches(2), process, store)
        assert store.saved == {}
    finally:
        test_is_over.set()
        signal.signal(signal.SIGUSR1, previous)


def test_the_number_of_batches_in_flight_can_rise_during_a_run() -> None:
    store = InMemoryResultStore()
    started: list[int] = []
    # Passes only if three batches are processed at the same time.
    together = threading.Barrier(3)

    def process(batch: Batch) -> BatchResult:
        started.append(batch.index)
        if batch.index > 0:
            together.wait(timeout=10)
        return _result_for(batch)

    def source() -> Iterator[Batch]:
        for batch in _batches(4):
            # The first one alone, until its result raises the number.
            assert started == [] or 0 in store.saved
            yield batch

    run_pipeline(source(), process, store, max_in_flight=lambda: 3 if store.saved else 1)

    assert sorted(store.saved) == [0, 1, 2, 3]


def test_the_number_of_batches_in_flight_can_fall_during_a_run() -> None:
    store = InMemoryResultStore()
    both_started = threading.Barrier(2)
    pulled: list[int] = []

    def source() -> Iterator[Batch]:
        for batch in _batches(4):
            if batch.index >= 2:
                assert len(store.saved) == len(pulled)
            pulled.append(batch.index)
            yield batch

    def process(batch: Batch) -> BatchResult:
        if batch.index < 2:
            both_started.wait(timeout=10)
        return _result_for(batch)

    run_pipeline(source(), process, store, max_in_flight=lambda: 1 if store.saved else 2)

    assert sorted(store.saved) == [0, 1, 2, 3]


def test_batches_that_finish_out_of_order_are_counted_as_they_finish() -> None:
    store = InMemoryResultStore(completed={1})
    may_finish = {index: threading.Event() for index in (0, 2, 3)}
    may_finish[3].set()
    done: list[tuple[int, list[int]]] = []

    def process(batch: Batch) -> BatchResult:
        assert may_finish[batch.index].wait(timeout=10)
        return _result_for(batch)

    def on_batch_done(count: int) -> None:
        done.append((count, list(store.saved)))
        if 3 in store.saved:
            may_finish[2].set()
        if 2 in store.saved:
            may_finish[0].set()

    run_pipeline(_batches(4), process, store, on_batch_done, max_in_flight=lambda: 3)

    # Batch 1 was saved before the run.
    assert done == [(1, []), (2, [3]), (3, [3, 2]), (4, [3, 2, 0])]
