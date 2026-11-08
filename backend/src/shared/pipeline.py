from collections.abc import Callable, Iterable
from typing import Protocol

from src.shared.types import Batch, BatchResult, RunSummary

Processor = Callable[[Batch], BatchResult]


class ResultStore(Protocol):
    """Saves batch results and records which batches are already complete."""

    def is_complete(self, index: int) -> bool: ...

    def save(self, result: BatchResult) -> None: ...


def run_pipeline(batches: Iterable[Batch], process: Processor, store: ResultStore) -> RunSummary:
    """Process batches one at a time and save each result, skipping batches the store has.

    Resuming by index assumes the source yields the same rows under the same index on every
    run, which requires stable batch boundaries from ParquetDAO.

    Raises:
        ValueError: If the processor returns a result for a different batch index.
    """
    processed = skipped = 0
    for batch in batches:
        if store.is_complete(batch.index):
            skipped += 1
            continue
        result = process(batch)
        if result.index != batch.index:
            raise ValueError(
                f"processor returned a result for batch {result.index}, expected {batch.index}"
            )
        store.save(result)
        processed += 1
    return RunSummary(processed=processed, skipped=skipped)
