from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.constants import JWT_ALGORITHM, SESSION_COOKIE_NAME
from src.config import settings
from tests.accounts.conftest import EMAIL, PASSWORD, log_in, make_user


def test_login_with_correct_password_sets_the_cookie_and_returns_the_profile(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "session_cookie_secure", True)
    user = make_user(db_session)

    response = log_in(client)

    assert response.status_code == 200
    assert response.json() == {
        "id": user.id,
        "email": EMAIL,
        "full_name": "Test Researcher",
        "role": "user",
        "must_change_password": False,
    }
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{SESSION_COOKIE_NAME}=")
    for attribute in ["httponly", "secure", "samesite=lax", "path=/api"]:
        assert attribute in cookie
    assert user.last_login_at is not None


def test_session_cookie_is_not_secure_when_disabled_for_local_http(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "session_cookie_secure", False)
    make_user(db_session)

    response = log_in(client)

    assert "secure" not in response.headers["set-cookie"].lower()


def test_login_email_is_trimmed_and_case_insensitive(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session)

    assert log_in(client, email="  Researcher@Lab.Example ").status_code == 200


@pytest.mark.parametrize(
    ("email", "password", "is_active"),
    [
        (EMAIL, "wrong password", True),
        ("nobody@lab.example", PASSWORD, True),
        (EMAIL, PASSWORD, False),
    ],
    ids=["wrong password", "unknown email", "deactivated account"],
)
def test_failed_logins_all_get_the_same_401(
    client: TestClient, db_session: Session, email: str, password: str, is_active: bool
) -> None:
    make_user(db_session, is_active=is_active)

    response = log_in(client, email=email, password=password)

    assert response.status_code == 401
    assert response.json() == {
        "code": "invalid_credentials",
        "message": "Incorrect email or password.",
        "details": None,
    }
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("is_active", [None, False], ids=["unknown email", "deactivated"])
def test_failed_login_without_an_active_account_still_verifies_a_hash(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    is_active: bool | None,
) -> None:
    if is_active is not None:
        make_user(db_session, is_active=is_active)
    verified_hashes: list[str] = []
    verify = security.verify_password

    def recording_verify(password: str, password_hash: str) -> bool:
        verified_hashes.append(password_hash)
        return verify(password, password_hash)

    monkeypatch.setattr(security, "verify_password", recording_verify)

    log_in(client)

    assert verified_hashes == [security.DUMMY_HASH]


def test_logout_clears_the_cookie_and_later_requests_get_401(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session)
    log_in(client)

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert SESSION_COOKIE_NAME not in client.cookies
    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_a_revoked_session_cookie_too(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session)
    log_in(client)
    user.token_version += 1
    db_session.flush()

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert SESSION_COOKIE_NAME not in client.cookies


def test_expired_session_gets_401(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session)
    expired = jwt.encode(
        {"sub": str(user.id), "ver": 0, "exp": datetime.now(UTC) - timedelta(seconds=1)},
        settings.jwt_secret.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )
    client.cookies.set(SESSION_COOKIE_NAME, expired)

    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"
