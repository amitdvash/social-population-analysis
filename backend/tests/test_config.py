import pytest

from src.config import Settings


def test_settings_load_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "db.example")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:w/rd#1")
    monkeypatch.setenv("POSTGRES_DB", "analysis")

    url = Settings(_env_file=None).database_url  # pyright: ignore[reportCallIssue]

    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password) == ("alice", "p@ss:w/rd#1")
    assert (url.host, url.port, url.database) == ("db.example", 6543, "analysis")
    assert url.render_as_string(hide_password=False) == (
        "postgresql+psycopg://alice:p%40ss%3Aw%2Frd%231@db.example:6543/analysis"
    )
