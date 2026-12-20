from abc import ABC, abstractmethod
from typing import ClassVar

from pydantic import JsonValue


class LLMProvider(ABC):
    """A service that runs language models; subclasses are registered in ``PROVIDERS``.

    Prompts hold posts, which are untrusted: a post can dictate the reply. A provider must
    not give the model tools or function calling, so a reply can never do more than be read.
    """

    # Sent with every request and able to change the reply, so runs store them.
    options: ClassVar[dict[str, JsonValue]]

    @property
    def repeats_replies(self) -> bool:
        """Whether the same prompt gets the same reply, so asking again cannot fix it."""
        return self.options.get("temperature") == 0

    @abstractmethod
    def complete(self, *, model: str, system: str, user: str) -> str:
        """Return the model's reply to one system instruction and one user message."""

    @abstractmethod
    def model_revision(self, model: str) -> str:
        """Return what identifies the model's exact weights, which its name does not."""
