from abc import ABC, abstractmethod
from typing import ClassVar


class LLMProvider(ABC):
    """A service that runs language models; subclasses are registered in ``PROVIDERS``."""

    # Whether posts leave the server, which researchers are told before a run starts.
    sends_posts_out: ClassVar[bool]

    @abstractmethod
    def complete(self, *, model: str, system: str, user: str) -> str:
        """Return the model's reply to one system instruction and one user message."""

    @abstractmethod
    def model_revision(self, model: str) -> str:
        """Return what identifies the model's exact weights, which its name does not."""
