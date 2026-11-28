import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.accounts import security, service
from src.accounts.constants import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from tests.accounts.conftest import EMAIL, PASSWORD, log_in, make_user

NEW_PASSWORD = "a brand new passphrase"


def change_password(client: TestClient, current: str, new: str) -> int:
    response = client.post(
        "/api/auth/change-password", json={"current_password": current, "new_password": new}
    )
    return response.status_code


def test_change_password_replaces_it_and_keeps_only_the_current_session(
    app: FastAPI, client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session, must_change_password=True)
    other_device = TestClient(app, base_url="https://testserver")
    log_in(other_device)
    log_in(client)

    assert change_password(client, PASSWORD, NEW_PASSWORD) == 204

    assert security.verify_password(NEW_PASSWORD, user.password_hash)
    assert user.must_change_password is False
    assert client.get("/api/auth/me").status_code == 200
    assert other_device.get("/api/auth/me").status_code == 401


def test_after_changing_the_password_the_new_one_logs_in(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session)
    log_in(client)
    change_password(client, PASSWORD, NEW_PASSWORD)

    assert log_in(client, password=PASSWORD).status_code == 401
    assert log_in(client, password=NEW_PASSWORD).status_code == 200


@pytest.mark.parametrize(
    ("current", "new", "code"),
    [
        ("wrong password", NEW_PASSWORD, "wrong_password"),
        (PASSWORD, "x" * (PASSWORD_MIN_LENGTH - 1), "invalid_password"),
        (PASSWORD, "x" * (PASSWORD_MAX_LENGTH + 1), "invalid_password"),
        (PASSWORD, EMAIL.upper(), "invalid_password"),
        (PASSWORD, PASSWORD, "invalid_password"),
    ],
    ids=["wrong current password", "too short", "too long", "same as email", "same as current"],
)
def test_rejected_password_change_gets_400_and_changes_nothing(
    client: TestClient, db_session: Session, current: str, new: str, code: str
) -> None:
    user = make_user(db_session, must_change_password=True)
    log_in(client)
    old_hash = user.password_hash

    response = client.post(
        "/api/auth/change-password", json={"current_password": current, "new_password": new}
    )

    assert response.status_code == 400
    assert response.json()["code"] == code
    assert (user.password_hash, user.must_change_password, user.token_version) == (
        old_hash,
        True,
        0,
    )
    assert client.get("/api/auth/me").status_code == 200


def test_change_password_without_a_session_gets_401(client: TestClient) -> None:
    assert change_password(client, PASSWORD, NEW_PASSWORD) == 401


def test_password_change_is_logged_with_the_user_and_client_ip(
    client: TestClient, db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    user = make_user(db_session)
    log_in(client)

    with caplog.at_level(logging.INFO, logger="src.accounts.service"):
        change_password(client, PASSWORD, NEW_PASSWORD)

    # TestClient connects from the address "testclient".
    assert f"Password changed by user {user.id} from testclient" in caplog.messages


def test_password_change_bumps_the_token_version_in_the_database_not_from_memory(
    db_session: Session,
) -> None:
    user = make_user(db_session)
    # Another change commits after this request loaded the user, so the loaded
    # token_version (0) is stale.
    db_session.execute(
        text("UPDATE users SET token_version = token_version + 1 WHERE id = :id"),
        {"id": user.id},
    )

    service.change_password(db_session, user, PASSWORD, NEW_PASSWORD, client_ip=None)

    stored = db_session.scalar(
        text("SELECT token_version FROM users WHERE id = :id"), {"id": user.id}
    )
    assert (user.token_version, stored) == (2, 2)
