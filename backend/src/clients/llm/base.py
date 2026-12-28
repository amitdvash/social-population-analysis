from abc import ABC, abstractmethod
from typing import ClassVar

from pydantic import JsonValue, SecretStr

from src.clients.llm.types import FreePlanLimits, LLMReply, RecommendedModel


class LLMProvider(ABC):
    """A service that runs language models; subclasses are registered in ``PROVIDERS``.

    Prompts hold posts, which are untrusted: a post can dictate the reply. A provider must
    not give the model tools or function calling, so a reply can never do more than be read.
    """

    # The provider's name as users see it.
    label: ClassVar[str]
    # Whether each user must save their own API key before using it.
    needs_api_key: ClassVar[bool]
    # Whether posts leave the server, which researchers are told before a run starts.
    sends_posts_out: ClassVar[bool]
    # Sent with every request and able to change the reply, so runs store them.
    options: ClassVar[dict[str, JsonValue]]
    # Offered wherever the provider is allowed. A local provider has none: its models are the
    # ones the installation downloads, in settings.llm_models.
    recommended_models: ClassVar[tuple[RecommendedModel, ...]] = ()
    # None when nothing is free, or nothing is limited.
    free_plan: ClassVar[FreePlanLimits | None] = None

    @property
    def repeats_replies(self) -> bool:
        """Whether the same prompt gets the same reply, so asking again cannot fix it."""
        return self.options.get("temperature") == 0

    @abstractmethod
    def complete(
        self, *, model: str, system: str, user: str, api_key: SecretStr | None = None
    ) -> LLMReply:
        """Return the model's reply to one system instruction and one user message.

        ``api_key`` is the user's own key, for a provider that needs one. It comes with each
        request because one instance serves every user; a provider must not keep it.
        """

    @abstractmethod
    def unavailable_reason(self, model: str) -> str | None:
        """Return why the model cannot answer now, in words for users, or None if it can."""

    @abstractmethod
    def model_revision(self, model: str) -> str | None:
        """Return what identifies the model's exact weights, or None if the provider hides it."""
