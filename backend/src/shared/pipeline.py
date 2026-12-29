from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Protocol

from src.exceptions import RunStoppingError
from src.shared.types import Batch, BatchResult, RunSummary

Processor = Callable[[Batch], BatchResult]


class ResultStore(Protocol):
    """Saves batch results and records which batches are already complete."""

    def is_complete(self, index: int) -> bool: ...

    def save(self, result: BatchResult) -> None: ...


def run_pipeline(
    batches: Iterable[Batch],
    process: Processor,
    store: ResultStore,
    on_batch_done: Callable[[int], None] | None = None,
    on_first_new_batch: Callable[[int], None] | None = None,
    *,
    max_in_flight: Callable[[], int] = lambda: 1,
) -> RunSummary:
    """Process batches and save each result, skipping batches the store has.

    Only ``process`` runs in other threads; batches are read, results saved and callbacks called
    in the caller's. A batch is read only when it can be processed at once.

    When a batch fails, or a callback raises a ``RunStoppingError``, no new batch starts, and the
    results of those already in flight are saved and reported before the error is raised. Any other
    exception from outside the processor (a callback, the store, the source, or a timeout that
    interrupts the wait) is raised at once: this worker may no longer be allowed to write, so
    nothing more is saved and the batches in flight are abandoned.

    Args:
        on_batch_done: Called after every batch, saved or skipped, with the number of
            batches done so far. An exception it raises stops the run before the next batch, as
            above.
        on_first_new_batch: Called once, before the first batch the store does not have, with
            the number of batches skipped before it. An exception it raises stops the run.
        max_in_flight: Returns how many batches may be processed at the same time. Asked before
            each new batch, so the number can change during a run.

    Raises:
        ValueError: If the processor returns a result for a different batch index.
    """
    processed = skipped = 0
    has_new_batch = False
    in_flight: list[Future[BatchResult]] = []
    failures: list[BaseException] = []

    def process_and_check(batch: Batch) -> BatchResult:
        result = process(batch)
        if result.index != batch.index:
            raise ValueError(
                f"processor returned a result for batch {result.index}, expected {batch.index}"
            )
        return result

    def report(callback: Callable[[int], None] | None, done: int) -> None:
        if callback is None:
            return
        try:
            callback(done)
        except RunStoppingError as stop:
            failures.append(stop)

    def save_finished(timeout: float | None = None) -> None:
        """Save the batches that ended, after waiting up to timeout for at least one."""
        nonlocal processed
        done, _ = wait(in_flight, timeout, FIRST_COMPLETED)
        for future in [future for future in in_flight if future in done]:
            in_flight.remove(future)
            failure = future.exception()
            if failure is not None:
                failures.append(failure)
                continue
            store.save(future.result())
            processed += 1
            report(on_batch_done, processed + skipped)

    def start(batch: Batch) -> None:
        # A thread of its own for each batch, since max_in_flight can rise and a pool cannot.
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="batch")
        in_flight.append(executor.submit(process_and_check, batch))
        executor.shutdown(wait=False)

    for batch in batches:
        if store.is_complete(batch.index):
            skipped += 1
            report(on_batch_done, processed + skipped)
            if failures:
                break
            continue
        save_finished(timeout=0)
        if not failures and not has_new_batch:
            has_new_batch = True
            report(on_first_new_batch, skipped)
        if failures:
            break
        start(batch)
        while not failures and len(in_flight) >= max_in_flight():
            save_finished()
        if failures:
            break
    while in_flight:
        save_finished()
    if failures:
        # A real failure is what to look at first, even if the run also has to stop.
        raise next(
            (failure for failure in failures if not isinstance(failure, RunStoppingError)),
            failures[0],
        )
    return RunSummary(processed=processed, skipped=skipped)
