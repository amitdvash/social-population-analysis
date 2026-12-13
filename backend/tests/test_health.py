from typing import NamedTuple

import pytest
from fastapi.testclient import TestClient

from src import main
from src.main import MIN_FREE_DISK_BYTES, create_app


class DiskUsage(NamedTuple):
    total: int
    used: int
    free: int


def client_with_free_bytes(monkeypatch: pytest.MonkeyPatch, free: int) -> TestClient:
    monkeypatch.setattr(
        main.shutil, "disk_usage", lambda path: DiskUsage(10 * free, 9 * free, free)
    )
    return TestClient(create_app())


def test_disk_health_is_ok_at_the_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    response = client_with_free_bytes(monkeypatch, MIN_FREE_DISK_BYTES).get("/api/health/disk")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_disk_health_is_low_below_the_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    response = client_with_free_bytes(monkeypatch, MIN_FREE_DISK_BYTES - 1).get("/api/health/disk")

    assert response.status_code == 503
    assert response.json()["code"] == "disk_low"
    assert not any(character.isdigit() for character in response.text)


def test_disk_health_checks_the_data_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    checked: list[object] = []

    def disk_usage(path: object) -> DiskUsage:
        checked.append(path)
        return DiskUsage(0, 0, MIN_FREE_DISK_BYTES)

    monkeypatch.setattr(main.shutil, "disk_usage", disk_usage)
    TestClient(create_app()).get("/api/health/disk")

    assert checked == [main.settings.data_dir]
