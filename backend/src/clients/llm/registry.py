from collections.abc import Callable
from functools import cache

from src.clients.llm.base import LLMProvider
from src.clients.llm.groq import GroqProvider
from src.clients.llm.ollama import OllamaProvider
from src.clients.llm.openrouter import OpenRouterProvider
from src.clients.llm.types import ModelPrice, RecommendedModel
from src.config import settings

PROVIDERS: dict[str, type[LLMProvider]] = {
    "ollama": OllamaProvider,
    "openrouter": OpenRouterProvider,
    "groq": GroqProvider,
}


def get_provider(name: str) -> LLMProvider:
    """Return the provider registered under this name.

    Raises:
        ValueError: the name is not in ``PROVIDERS``.
    """
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ValueError(f"Unknown LLM provider {name!r}; add it to PROVIDERS")
    return _create(provider)


@cache
def _create(provider: Callable[[], LLMProvider]) -> LLMProvider:
    """Keep one instance per process, so its connections and what it remembers are shared."""
    return provider()


def provider_label(name: str) -> str:
    """Return the provider's name as users see it, also for a stored name no longer registered."""
    provider = PROVIDERS.get(name)
    return name if provider is None else provider.label


def available_models() -> list[tuple[str, RecommendedModel]]:
    """Return the models this installation offers, each with its provider's name.

    The local ones come from ``settings.llm_models``, and the outside ones from the providers
    that ``settings.llm_providers`` allows.
    """
    # A local model has an id of its own: it is usually a compressed version, so its scores
    # are not those of the same model at an outside provider.
    local = [
        (
            item.provider,
            RecommendedModel(
                model_id=f"{item.provider}/{item.model}",
                model=item.model,
                label=item.label,
                price=ModelPrice.FREE,
            ),
        )
        for item in settings.llm_models
    ]
    outside = [
        (name, model)
        for name in settings.llm_providers
        for model in PROVIDERS[name].recommended_models
    ]
    return local + outside


def check_configured_models() -> None:
    """Refuse settings that name a wrong provider, so the app fails at start-up.

    Raises:
        ValueError: ``settings.llm_models`` has a provider that is not local, or
            ``settings.llm_providers`` one that is not an outside provider.
    """
    outside = {name for name, provider in PROVIDERS.items() if provider.sends_posts_out}
    _check_names("LLM_MODELS", {model.provider for model in settings.llm_models}, outside)
    _check_names("LLM_PROVIDERS", set(settings.llm_providers), PROVIDERS.keys() - outside)


def _check_names(variable: str, names: set[str], wrong_kind: set[str]) -> None:
    allowed = PROVIDERS.keys() - wrong_kind
    if unknown := names - PROVIDERS.keys():
        raise ValueError(
            f"{variable} names unknown providers {sorted(unknown)}; it can name {sorted(allowed)}"
        )
    if misplaced := names & wrong_kind:
        raise ValueError(
            f"{variable} cannot name {sorted(misplaced)}: LLM_MODELS lists local models, and "
            f"LLM_PROVIDERS allows outside providers; it can name {sorted(allowed)}"
        )
