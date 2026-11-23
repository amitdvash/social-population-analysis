from src.shared.types import BatchResult


class InMemoryResultStore:
    """Keeps saved results in a dict; preset indexes count as already complete."""

    def __init__(self, completed: set[int] | None = None) -> None:
        self.completed = set(completed or ())
        self.saved: dict[int, BatchResult] = {}

    def is_complete(self, index: int) -> bool:
        return index in self.completed or index in self.saved

    def save(self, result: BatchResult) -> None:
        self.saved[result.index] = result
