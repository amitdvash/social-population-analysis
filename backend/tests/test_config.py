import re
from pathlib import Path

import pytest
import yaml
from dotenv import dotenv_values
from pydantic import ValidationError

from src.config import (
    EXAMPLE_API_KEYS_SECRET,
    EXAMPLE_JWT_SECRET,
    EXAMPLE_POSTGRES_APP_PASSWORD,
    REPO_ROOT,
    Environment,
    Settings,
    UpdateChannel,
)


def load_settings(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> Settings:
    """Build Settings from environment variables only, ignoring any .env file."""
    environment = {
        "POSTGRES_HOST": "db.example",
        "POSTGRES_PORT": "6543",
        "POSTGRES_DB": "analysis",
        "POSTGRES_APP_USER": "alice",
        "POSTGRES_APP_PASSWORD": "p@ss:w/rd#1",
        "REDIS_HOST": "queue.example",
        "REDIS_PORT": "6390",
        "JWT_SECRET": "x" * 32,
        "API_KEYS_SECRET": "k" * 32,
        "SESSION_COOKIE_SECURE": "true",
        "ENVIRONMENT": "development",
        "PUBLIC_BASE_URL": "https://analysis.example",
        **overrides,
    }
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_settings_load_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    url = load_settings(monkeypatch).database_url

    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password) == ("alice", "p@ss:w/rd#1")
    assert (url.host, url.port, url.database) == ("db.example", 6543, "analysis")
    assert url.render_as_string(hide_password=False) == (
        "postgresql+psycopg://alice:p%40ss%3Aw%2Frd%231@db.example:6543/analysis"
    )


def test_redis_url_points_at_database_0_of_the_configured_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert load_settings(monkeypatch).redis_url == "redis://queue.example:6390/0"


def test_settings_reject_an_active_job_limit_below_1(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="max_active_jobs_per_user"):
        load_settings(monkeypatch, MAX_ACTIVE_JOBS_PER_USER="0")


def test_settings_reject_a_number_of_parallel_llm_requests_below_1(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError, match="llm_parallel_requests"):
        load_settings(monkeypatch, LLM_PARALLEL_REQUESTS="0")


def test_settings_reject_a_jwt_secret_shorter_than_32_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError, match="jwt_secret"):
        load_settings(monkeypatch, JWT_SECRET="x" * 31)


@pytest.mark.parametrize("secret", [None, "", "k" * 31], ids=["no line", "empty", "too short"])
def test_a_missing_or_short_api_keys_secret_says_which_variable_and_how_to_set_it(
    monkeypatch: pytest.MonkeyPatch, secret: str | None
) -> None:
    load_settings(monkeypatch)
    if secret is None:
        monkeypatch.delenv("API_KEYS_SECRET")
    else:
        monkeypatch.setenv("API_KEYS_SECRET", secret)

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    message = str(error.value)
    assert "API_KEYS_SECRET is missing or shorter than 32 characters" in message
    assert "./setup.sh" in message
    assert "openssl rand -hex 48" in message
    assert "k" * 31 not in message


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"JWT_SECRET": EXAMPLE_JWT_SECRET}, "JWT_SECRET is the public .env.example value"),
        (
            {"API_KEYS_SECRET": EXAMPLE_API_KEYS_SECRET},
            "API_KEYS_SECRET is the public .env.example value",
        ),
        (
            {"POSTGRES_APP_PASSWORD": EXAMPLE_POSTGRES_APP_PASSWORD},
            "POSTGRES_APP_PASSWORD is the public .env.example value",
        ),
        ({"SESSION_COOKIE_SECURE": "false"}, "SESSION_COOKIE_SECURE must be true"),
        ({"PUBLIC_BASE_URL": "http://localhost:5173"}, "PUBLIC_BASE_URL must be an https://"),
    ],
    ids=[
        "example JWT secret",
        "example API keys secret",
        "example app password",
        "insecure cookie",
        "http links",
    ],
)
def test_production_refuses_development_values(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, str], error: str
) -> None:
    with pytest.raises(ValidationError, match=error):
        load_settings(monkeypatch, ENVIRONMENT="production", **overrides)


def test_settings_errors_do_not_print_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError) as error:
        load_settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET=EXAMPLE_JWT_SECRET)

    assert EXAMPLE_JWT_SECRET not in str(error.value)
    assert "p@ss:w/rd#1" not in str(error.value)


def test_production_accepts_a_real_secret_with_secure_cookies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_settings(monkeypatch, ENVIRONMENT="production")

    assert settings.environment is Environment.PRODUCTION


@pytest.mark.parametrize("secure", ["true", "false"])
def test_development_accepts_the_example_values(
    monkeypatch: pytest.MonkeyPatch, secure: str
) -> None:
    settings = load_settings(
        monkeypatch,
        JWT_SECRET=EXAMPLE_JWT_SECRET,
        API_KEYS_SECRET=EXAMPLE_API_KEYS_SECRET,
        POSTGRES_APP_PASSWORD=EXAMPLE_POSTGRES_APP_PASSWORD,
        SESSION_COOKIE_SECURE=secure,
    )

    assert settings.environment is Environment.DEVELOPMENT


def test_example_values_match_the_ones_in_env_example() -> None:
    # If they drift apart, the production check stops recognizing the public values.
    env_example = (REPO_ROOT / ".env.example").read_text()

    assert f"JWT_SECRET={EXAMPLE_JWT_SECRET}\n" in env_example
    assert f"API_KEYS_SECRET={EXAMPLE_API_KEYS_SECRET}\n" in env_example
    assert f"POSTGRES_APP_PASSWORD={EXAMPLE_POSTGRES_APP_PASSWORD}\n" in env_example


def test_the_llm_models_are_read_as_a_json_list(monkeypatch: pytest.MonkeyPatch) -> None:
    value = '[{"provider": "ollama", "model": "qwen3:4b", "label": "Qwen"}]'

    [model] = load_settings(monkeypatch, LLM_MODELS=value).llm_models

    assert (model.provider, model.model, model.label) == ("ollama", "qwen3:4b", "Qwen")


@pytest.mark.parametrize(
    ("value", "providers"),
    [
        ("", []),
        ("groq", ["groq"]),
        (" openrouter, groq ", ["openrouter", "groq"]),
        ("groq,groq", ["groq"]),
    ],
)
def test_the_llm_providers_are_names_separated_by_commas(
    monkeypatch: pytest.MonkeyPatch, value: str, providers: list[str]
) -> None:
    assert load_settings(monkeypatch, LLM_PROVIDERS=value).llm_providers == providers


def test_no_outside_llm_provider_is_allowed_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_PROVIDERS", raising=False)

    assert load_settings(monkeypatch).llm_providers == []


def test_models_dir_defaults_to_models_at_the_repo_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MODELS_DIR", raising=False)

    assert load_settings(monkeypatch).models_dir == REPO_ROOT / "models"


def test_models_dir_and_omp_num_threads_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = load_settings(monkeypatch, MODELS_DIR=str(tmp_path), OMP_NUM_THREADS="6")

    assert settings.models_dir == tmp_path
    assert settings.omp_num_threads == 6


def test_omp_num_threads_is_unset_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)

    assert load_settings(monkeypatch).omp_num_threads is None


def test_settings_reject_zero_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        load_settings(monkeypatch, OMP_NUM_THREADS="0")


@pytest.mark.parametrize("service", ["api", "worker-light", "worker-heavy"])
def test_production_compose_environment_passes_the_production_checks(
    monkeypatch: pytest.MonkeyPatch, service: str
) -> None:
    # A server .env copied from .env.example sits under the compose environment, so the
    # compose file alone must make each service pass the production checks.
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.prod.yml").read_text())
    # Interpolates ${NAME...} from the server's .env, as docker compose does.
    llm_models = '[{"provider": "ollama", "model": "qwen3:4b", "label": "Qwen"}]'
    server_env = {
        "SITE_DOMAIN": "analysis.example.org",
        "LLM_MODELS": llm_models,
        "OMP_NUM_THREADS": "6",
    }
    service_environment = {
        name: re.sub(r"\$\{(\w+)[^}]*\}", lambda match: server_env[match[1]], str(value))
        for name, value in compose["services"][service]["environment"].items()
    }
    environment = {
        **dotenv_values(REPO_ROOT / ".env.example"),
        "JWT_SECRET": "y" * 32,
        "API_KEYS_SECRET": "z" * 32,
        "POSTGRES_APP_PASSWORD": "a-real-password",
        **service_environment,
    }
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, str(value))

    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.environment is Environment.PRODUCTION
    assert settings.session_cookie_secure
    assert settings.public_base_url == "https://analysis.example.org"
    assert [model.model for model in settings.llm_models] == ["qwen3:4b"]


@pytest.mark.parametrize("value", ["", "releases"])
def test_an_empty_update_channel_is_releases(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    settings = load_settings(monkeypatch, UPDATE_CHANNEL=value)

    assert settings.update_channel is UpdateChannel.RELEASES


def test_an_unknown_update_channel_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="update_channel"):
        load_settings(monkeypatch, UPDATE_CHANNEL="nightly")
