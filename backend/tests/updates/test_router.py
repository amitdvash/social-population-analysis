from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.clients import github
from src.clients import redis as redis_client
from src.clients.github import GitHubRelease, GitHubUnavailableError
from src.config import UpdateChannel, settings
from tests.auth_helpers import EMAIL, log_in, make_user
from tests.features.helpers import set_toggle

pytestmark = pytest.mark.usefixtures("redis_server")

ADMIN_EMAIL = "admin@lab.example"
NOTHING_NEW = {"release": None, "check_failed": False}
CHECK_FAILED = {"release": None, "check_failed": True}

Publish = Callable[[str | None], list[None]]


@pytest.fixture
def admin_client(client: TestClient, db_session: Session) -> TestClient:
    make_user(db_session, email=ADMIN_EMAIL, role=Role.ADMIN)
    log_in(client, ADMIN_EMAIL)
    return client


@pytest.fixture
def publish(monkeypatch: pytest.MonkeyPatch) -> Publish:
    """Make a tag the newest release (None: there is none); returns the checks made."""

    def publish(tag: str | None) -> list[None]:
        checks: list[None] = []

        def get_newest_release() -> GitHubRelease | None:
            checks.append(None)
            if tag is None:
                return None
            return GitHubRelease.model_validate(
                {
                    "tag_name": tag,
                    "body": "What is new",
                    "html_url": "https://github.com/example",
                    "published_at": "2027-01-10T08:00:00Z",
                }
            )

        monkeypatch.setattr(github, "get_newest_release", get_newest_release)
        return checks

    return publish


@pytest.mark.parametrize(
    ("current", "newest", "is_newer"),
    [
        ("v1.2.0", "v1.10.0", True),
        ("v1.2.0", "v1.2.0", False),
        # Five commits after 1.2.0.
        ("v1.2.0-5-gabc1234", "v1.2.0", False),
        ("v1.2.0-5-gabc1234", "v1.3.0", True),
        ("v2.0.0", "v1.9.9", False),
        ("v0.9.0", "v1.0.0", True),
        ("v0.10.1", "v0.9.0", False),
        # A commit from before the first version.
        ("abc1234", "v1.0.0", True),
        ("v1.2.0", "nightly", False),
        # Development.
        ("", "v1.3.0", False),
    ],
)
def test_an_admin_learns_only_of_a_newer_version(
    admin_client: TestClient,
    publish: Publish,
    monkeypatch: pytest.MonkeyPatch,
    current: str,
    newest: str,
    is_newer: bool,
) -> None:
    publish(newest)
    monkeypatch.setattr(settings, "app_version", current)

    response = admin_client.get("/api/admin/update")

    assert response.status_code == 200
    assert response.json() == {
        "release": {
            "version": newest.removeprefix("v"),
            "notes": "What is new",
            "url": "https://github.com/example",
            "published_at": "2027-01-10T08:00:00Z",
        }
        if is_newer
        else None,
        "check_failed": False,
    }


@pytest.mark.parametrize("newest", ["v1.3.0", None])
def test_github_is_not_asked_again_on_the_next_page(
    admin_client: TestClient, publish: Publish, monkeypatch: pytest.MonkeyPatch, newest: str | None
) -> None:
    checks = publish(newest)
    monkeypatch.setattr(settings, "app_version", "v1.2.0")

    first = admin_client.get("/api/admin/update").json()
    second = admin_client.get("/api/admin/update").json()

    assert first == second
    assert (first["release"] is None) == (newest is None)
    assert len(checks) == 1


@pytest.mark.parametrize(
    ("app_version", "version", "later_changes", "commit"),
    [
        ("v0.9.0", "0.9.0", 0, None),
        ("v0.9.0-12-gabc1234", "0.9.0", 12, "abc1234"),
        # A commit from before the first version.
        ("abc1234", None, 0, "abc1234"),
        # Development.
        ("", None, 0, None),
    ],
)
def test_the_version_is_told_apart_from_the_changes_after_it(
    admin_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    app_version: str,
    version: str | None,
    later_changes: int,
    commit: str | None,
) -> None:
    monkeypatch.setattr(settings, "app_version", app_version)

    assert admin_client.get("/api/admin/version").json() == {
        "version": version,
        "later_changes": later_changes,
        "commit": commit,
        "update_channel": "releases",
    }


def test_a_failed_check_is_told_apart_from_no_new_version_and_not_repeated(
    admin_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    checks: list[None] = []

    def fail() -> None:
        checks.append(None)
        raise GitHubUnavailableError

    monkeypatch.setattr(github, "get_newest_release", fail)
    monkeypatch.setattr(settings, "app_version", "v1.2.0")

    assert admin_client.get("/api/admin/update").json() == CHECK_FAILED
    assert admin_client.get("/api/admin/update").json() == CHECK_FAILED
    assert len(checks) == 1


def test_the_notice_goes_away_once_the_version_is_installed(
    admin_client: TestClient, publish: Publish, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish("v1.3.0")
    monkeypatch.setattr(settings, "app_version", "v1.2.0")
    assert admin_client.get("/api/admin/update").json()["release"] is not None

    monkeypatch.setattr(settings, "app_version", "v1.3.0")

    assert admin_client.get("/api/admin/update").json() == NOTHING_NEW


def test_an_installation_that_follows_main_never_asks_github(
    admin_client: TestClient, publish: Publish, monkeypatch: pytest.MonkeyPatch
) -> None:
    checks = publish("v1.3.0")
    monkeypatch.setattr(settings, "app_version", "v1.2.0")
    monkeypatch.setattr(settings, "update_channel", UpdateChannel.MAIN)

    assert admin_client.get("/api/admin/update").json() == NOTHING_NEW
    assert checks == []


def test_turned_off_it_never_asks_github_and_the_version_stays(
    admin_client: TestClient,
    db_session: Session,
    publish: Publish,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checks = publish("v1.3.0")
    monkeypatch.setattr(settings, "app_version", "v1.2.0")
    set_toggle(db_session, "update_notice", False)

    off = admin_client.get("/api/admin/update")

    assert (off.status_code, off.json()["code"]) == (404, "feature_disabled")
    assert checks == []
    assert admin_client.get("/api/admin/version").json() == {
        "version": "1.2.0",
        "later_changes": 0,
        "commit": None,
        "update_channel": "releases",
    }


def test_without_redis_there_is_no_notice_and_no_error(
    admin_client: TestClient, publish: Publish, monkeypatch: pytest.MonkeyPatch
) -> None:
    class DownRedis:
        def get(self, key: str) -> None:
            raise RedisConnectionError

    checks = publish("v1.3.0")
    monkeypatch.setattr(settings, "app_version", "v1.2.0")
    monkeypatch.setattr(redis_client, "get_redis", DownRedis)

    assert admin_client.get("/api/admin/update").json() == CHECK_FAILED
    assert checks == []


@pytest.mark.parametrize("path", ["/api/admin/update", "/api/admin/version"])
def test_only_an_admin_sees_it(client: TestClient, db_session: Session, path: str) -> None:
    assert client.get(path).status_code == 401
    make_user(db_session)
    log_in(client, EMAIL)

    assert client.get(path).status_code == 403
