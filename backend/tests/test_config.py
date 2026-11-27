import pytest
from pydantic import ValidationError

from src.config import Settings


def test_settings_load_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "db.example")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:w/rd#1")
    monkeypatch.setenv("POSTGRES_DB", "analysis")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)

    url = Settings(_env_file=None).database_url  # pyright: ignore[reportCallIssue]

    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password) == ("alice", "p@ss:w/rd#1")
    assert (url.host, url.port, url.database) == ("db.example", 6543, "analysis")
    assert url.render_as_string(hide_password=False) == (
        "postgresql+psycopg://alice:p%40ss%3Aw%2Frd%231@db.example:6543/analysis"
    )


def test_settings_reject_a_jwt_secret_shorter_than_32_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in {
        "POSTGRES_HOST": "db.example",
        "POSTGRES_PORT": "6543",
        "POSTGRES_USER": "alice",
        "POSTGRES_PASSWORD": "secret",
        "POSTGRES_DB": "analysis",
        "JWT_SECRET": "x" * 31,
    }.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]
