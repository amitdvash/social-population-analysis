import pytest
from pydantic import ValidationError

from src.config import EXAMPLE_JWT_SECRET, REPO_ROOT, Settings


def load_settings(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> Settings:
    """Build Settings from environment variables only, ignoring any .env file."""
    environment = {
        "POSTGRES_HOST": "db.example",
        "POSTGRES_PORT": "6543",
        "POSTGRES_USER": "alice",
        "POSTGRES_PASSWORD": "p@ss:w/rd#1",
        "POSTGRES_DB": "analysis",
        "JWT_SECRET": "x" * 32,
        "SESSION_COOKIE_SECURE": "true",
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


def test_settings_reject_a_jwt_secret_shorter_than_32_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError, match="jwt_secret"):
        load_settings(monkeypatch, JWT_SECRET="x" * 31)


def test_settings_reject_the_example_jwt_secret_when_cookies_are_secure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError, match="public .env.example value"):
        load_settings(monkeypatch, JWT_SECRET=EXAMPLE_JWT_SECRET, SESSION_COOKIE_SECURE="true")


def test_settings_accept_the_example_jwt_secret_for_local_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_settings(
        monkeypatch, JWT_SECRET=EXAMPLE_JWT_SECRET, SESSION_COOKIE_SECURE="false"
    )

    assert settings.jwt_secret.get_secret_value() == EXAMPLE_JWT_SECRET


def test_example_secret_matches_the_value_in_env_example() -> None:
    # If the two drift apart, the guard above stops recognizing the public value.
    env_example = (REPO_ROOT / ".env.example").read_text()

    assert f"JWT_SECRET={EXAMPLE_JWT_SECRET}\n" in env_example
