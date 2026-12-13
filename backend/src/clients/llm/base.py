from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """A service that runs language models; subclasses are registered in ``PROVIDERS``."""

    @abstractmethod
    def complete(self, *, model: str, system: str, user: str) -> str:
        """Return the model's reply to one system instruction and one user message."""

    @abstractmethod
    def model_revision(self, model: str) -> str:
        """Return what identifies the model's exact weights, which its name does not."""
