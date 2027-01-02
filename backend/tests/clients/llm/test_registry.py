import pytest

from src.clients.llm.registry import available_models
from src.config import LLMModel, settings
from src.main import create_app


def test_the_app_does_not_start_with_an_unknown_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    misspelled = LLMModel(provider="Ollama", model="llama3.1:8b", label="Llama")
    monkeypatch.setattr(settings, "llm_models", [misspelled])

    with pytest.raises(ValueError, match=r"LLM_MODELS names unknown providers \['Ollama'\]"):
        create_app()


@pytest.mark.parametrize(
    ("providers", "message"),
    [
        (["grok"], r"LLM_PROVIDERS names unknown providers \['grok'\]"),
        (["ollama"], r"LLM_PROVIDERS cannot name \['ollama'\]"),
    ],
)
def test_the_app_does_not_start_with_a_wrong_outside_provider(
    monkeypatch: pytest.MonkeyPatch, providers: list[str], message: str
) -> None:
    monkeypatch.setattr(settings, "llm_providers", providers)

    with pytest.raises(ValueError, match=message):
        create_app()


def test_an_outside_provider_is_not_allowed_through_the_list_of_local_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outside = LLMModel(provider="groq", model="openai/gpt-oss-20b", label="GPT")
    monkeypatch.setattr(settings, "llm_models", [outside])

    with pytest.raises(ValueError, match=r"LLM_MODELS cannot name \['groq'\]"):
        create_app()


def test_the_same_model_has_one_id_at_every_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    local = LLMModel(provider="ollama", model="gpt-oss:20b", label="Local")
    monkeypatch.setattr(settings, "llm_models", [local])
    monkeypatch.setattr(settings, "llm_providers", ["groq", "openrouter"])

    ids = [(provider, model.model_id) for provider, model in available_models()]

    assert ids == [
        ("ollama", "ollama/gpt-oss:20b"),
        ("groq", "gpt-oss-120b"),
        ("groq", "gpt-oss-20b"),
        ("openrouter", "gpt-6.3-astra"),
        ("openrouter", "gpt-6.2-sol"),
        ("openrouter", "gpt-6-luna"),
        ("openrouter", "claude-opus-5.6"),
        ("openrouter", "claude-sonnet-5.6"),
        ("openrouter", "claude-haiku-5.5"),
        ("openrouter", "gemini-4-carbon"),
        ("openrouter", "gemini-helium"),
        ("openrouter", "gemini-3.5-flash-lite"),
        ("openrouter", "grok-4.7"),
        ("openrouter", "muse-wonder"),
        ("openrouter", "mistral-large-4"),
        ("openrouter", "deepseek-v4.1-flash-1214"),
        ("openrouter", "qwen4-max"),
        ("openrouter", "gpt-oss-120b"),
        ("openrouter", "gpt-oss-20b"),
        ("openrouter", "glm-5.3"),
        ("openrouter", "gemma-4-31b"),
    ]


def test_only_the_models_we_ran_a_questionnaire_on_count_as_tested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_models", [])
    monkeypatch.setattr(settings, "llm_providers", ["groq", "openrouter"])

    tested = {model.model_id for _, model in available_models() if model.is_tested}

    assert tested == {"glm-5.3", "gpt-oss-120b", "gpt-oss-20b"}
