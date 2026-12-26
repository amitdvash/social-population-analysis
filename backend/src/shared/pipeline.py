from collections.abc import Callable, Iterable
from typing import Protocol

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
) -> RunSummary:
    """Process batches one at a time and save each result, skipping batches the store has.

    Args:
        on_batch_done: Called after every batch, saved or skipped, with the number of
            batches done so far. An exception it raises stops the run before the next batch.
        on_first_new_batch: Called once, before the first batch the store does not have, with
            the number of batches skipped before it. An exception it raises stops the run.

    Raises:
        ValueError: If the processor returns a result for a different batch index.
    """
    processed = skipped = 0
    for batch in batches:
        if store.is_complete(batch.index):
            skipped += 1
        else:
            if processed == 0 and on_first_new_batch is not None:
                on_first_new_batch(skipped)
            result = process(batch)
            if result.index != batch.index:
                raise ValueError(
                    f"processor returned a result for batch {result.index}, expected {batch.index}"
                )
            store.save(result)
            processed += 1
        if on_batch_done is not None:
            on_batch_done(processed + skipped)
    return RunSummary(processed=processed, skipped=skipped)
