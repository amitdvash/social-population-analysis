from collections.abc import Callable
from functools import cache

from src.clients.llm.base import LLMProvider
from src.clients.llm.ollama import OllamaProvider
from src.config import settings

PROVIDERS: dict[str, type[LLMProvider]] = {
    "ollama": OllamaProvider,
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


def check_configured_models() -> None:
    """Refuse a model list that names an unknown provider, so the app fails at start-up.

    Raises:
        ValueError: a provider in ``settings.llm_models`` is not in ``PROVIDERS``.
    """
    unknown = {model.provider for model in settings.llm_models} - PROVIDERS.keys()
    if unknown:
        raise ValueError(
            f"LLM_MODELS names unknown providers {sorted(unknown)}; "
            f"the known ones are {sorted(PROVIDERS)}"
        )
