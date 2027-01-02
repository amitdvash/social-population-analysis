from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import ClassVar

from pydantic import JsonValue, SecretStr

from src.clients.llm.types import (
    FreePlanLimits,
    ListedModel,
    LLMReply,
    LLMUsage,
    ModelAbilities,
    ModelPrice,
    OfferedModel,
    ReasoningLevel,
)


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
    # What a request sends besides the prompt, unless ``request_options`` says otherwise.
    options: ClassVar[dict[str, JsonValue]]
    # On for every user wherever the provider is allowed, until the user turns one off. A local
    # provider has none: its models are the ones the installation downloads, in
    # settings.llm_models.
    recommended_models: ClassVar[tuple[OfferedModel, ...]] = ()

    @property
    def repeats_replies(self) -> bool:
        """Whether the same prompt gets the same reply, so asking again cannot fix it."""
        return self.options.get("temperature") == 0

    @classmethod
    def price_of(cls, model: str) -> ModelPrice:
        """Return what a run on the model costs, from its name alone."""
        return ModelPrice.PAID

    @classmethod
    def free_plan_of(cls, model: str) -> FreePlanLimits | None:
        """Return what holds back a free account on the model, or None if nothing does."""
        return next(
            (item.free_plan for item in cls.recommended_models if item.model == model), None
        )

    @classmethod
    def weights_of(cls, model: str) -> str:
        """Return the model's name without what does not change its weights, such as a price."""
        return model

    def list_models(self, api_key: SecretStr | None) -> list[ListedModel]:
        """Return every model in the provider's current list that a run could use.

        That means text in and out, JSON replies, and no tools or search of its own, as far as the
        provider tells. A page waits for the answer. A local provider offers only what the
        installation set, and keeps this default.

        Raises:
            LLMKeyMissingError, LLMKeyRejectedError: the list needs a key, and there is none, or
                it is not accepted.
            LLMUnavailableError: the provider did not answer, or not with its list.
        """
        return []

    def abilities(self, model: str) -> ModelAbilities:
        """Return which reasoning levels and longer prompts a run on this model may choose.

        The run form waits for the answer. A provider that offers no choice keeps this default.

        Raises:
            LLMRequestError: the provider did not say, or no longer offers the model.
        """
        return ModelAbilities()

    def request_options(
        self, model: str, reasoning: ReasoningLevel | None = None
    ) -> dict[str, JsonValue]:
        """Return the options for a run on this model, to give to ``complete``.

        They can change the reply, so a run asks once, stores them, and sends the same ones until
        it ends.

        Args:
            reasoning: One of the model's ``abilities``. None: low where the model takes it, and
                otherwise its own default.

        Raises:
            LLMRequestError: the provider cannot run the model now, or did not say how.
        """
        return dict(self.options)

    @abstractmethod
    def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        options: Mapping[str, JsonValue],
        api_key: SecretStr | None = None,
    ) -> LLMReply:
        """Return the model's reply to one system instruction and one user message.

        ``options`` are what ``request_options`` gave when the run started.
        ``api_key`` is the user's own key, for a provider that needs one. It comes with each
        request because one instance serves every user; a provider must not keep it.
        """

    def parallel_requests(self, model: str, api_key: SecretStr | None) -> int:
        """Return how many requests one run may send at the same time now.

        Asked before each new request, so the answer may change during a run.
        """
        return 1

    @abstractmethod
    def unavailable_reason(self, model: str) -> str | None:
        """Return why the model cannot answer now, in words for users, or None if it can."""

    @abstractmethod
    def model_revision(self, model: str) -> str | None:
        """Return what identifies the model's exact weights, or None if the provider hides it."""

    def usage(self, api_key: SecretStr, models: Sequence[str]) -> LLMUsage:
        """Return what is left on the account behind this key for these models.

        A page waits for the answer, so it must come within a few seconds. A provider that
        reports nothing keeps this default.

        Raises:
            LLMKeyRejectedError: the provider does not accept the key.
            LLMUnavailableError: the provider did not answer, or not with its usage.
        """
        return LLMUsage()
