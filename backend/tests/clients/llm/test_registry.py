import pytest

from src.config import LLMModel, settings
from src.main import create_app


def test_the_app_does_not_start_with_an_unknown_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    misspelled = LLMModel(provider="Ollama", model="llama3.1:8b", label="Llama")
    monkeypatch.setattr(settings, "llm_models", [misspelled])

    with pytest.raises(ValueError, match=r"LLM_MODELS names unknown providers \['Ollama'\]"):
        create_app()
