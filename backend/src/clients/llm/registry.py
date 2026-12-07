from src.clients.llm.base import LLMProvider
from src.clients.llm.huggingface import HuggingFaceProvider
from src.clients.llm.ollama import OllamaProvider

PROVIDERS: dict[str, type[LLMProvider]] = {
    "huggingface": HuggingFaceProvider,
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
    return provider()
