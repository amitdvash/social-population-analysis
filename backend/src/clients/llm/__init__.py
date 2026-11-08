from src.clients.llm.base import LLMProvider
from src.clients.llm.mock import MockProvider


def get_provider() -> LLMProvider:
    """Return the local mock until the laboratory service contract is available."""
    return MockProvider()
