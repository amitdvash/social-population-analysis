from typing import Protocol


class LLMProvider(Protocol):
    """Return structured JSON for a system instruction and a JSON payload."""

    name: str

    def complete(self, *, system: str, payload: str) -> str:
        """Return the provider's JSON response without application-side scoring."""
        ...
