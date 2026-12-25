import logging
import re
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

from src.accounts import security, service
from src.accounts.models import PasswordResetToken
from src.config import settings
from src.features.models import FeatureToggle
from tests.auth_helpers import EMAIL, PASSWORD, log_in, make_user
from tests.conftest import TurnOnFeatures

NEW_PASSWORD = "a brand new passphrase"
BASE_URL = "https://analysis.example"


@pytest.fixture(autouse=True)
def password_reset_on(turn_on_features: TurnOnFeatures) -> None:
    turn_on_features("password_reset_email")


@pytest.fixture
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[EmailMessage]:
    """Turns sending on and records each message in place of the SMTP client."""
    monkeypatch.setattr(settings, "smtp_host", "smtp.example")
    monkeypatch.setattr(settings, "smtp_user", "noreply@lab.example")
    monkeypatch.setattr(settings, "public_base_url", BASE_URL)
    sent: list[EmailMessage] = []
    monkeypatch.setattr(service.smtp, "send_email", sent.append)
    return sent


def forgot_password(client: TestClient, email: str = EMAIL) -> Response:
    return client.post("/api/auth/forgot-password", json={"email": email})


def reset_password(client: TestClient, token: str, new_password: str = NEW_PASSWORD) -> Response:
    return client.post(
        "/api/auth/reset-password", json={"token": token, "new_password": new_password}
    )


def link_in(message: EmailMessage) -> str:
    match = re.search(r"https://\S+", message.get_content())
    assert match
    return match.group()


def token_in(message: EmailMessage) -> str:
    return link_in(message).split("#token=")[1]


def request_token(client: TestClient, sent_emails: list[EmailMessage]) -> str:
    forgot_password(client)
    return token_in(sent_emails[-1])


def stored_tokens(db_session: Session) -> list[PasswordResetToken]:
    return list(db_session.scalars(select(PasswordResetToken).order_by(PasswordResetToken.id)))


def test_an_active_account_gets_an_email_with_a_reset_link(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    make_user(db_session)

    response = forgot_password(client, "  Researcher@Lab.Example ")

    assert response.status_code == 202
    [message] = sent_emails
    assert message["To"] == EMAIL
    assert "noreply@lab.example" in message["From"]
    # In the fragment, which browsers never send, so it stays out of the nginx access log.
    assert link_in(message).startswith(f"{BASE_URL}/reset-password#token=")
    body = message.get_content()
    assert "within 1 hour" in body
    assert "ignore this email" in body
    assert "לשעה אחת" in body


def test_unknown_and_known_emails_get_the_same_response(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    make_user(db_session)

    known = forgot_password(client)
    unknown = forgot_password(client, "nobody@lab.example")

    assert (unknown.status_code, unknown.content) == (known.status_code, known.content)
    assert len(sent_emails) == 1


def test_a_deactivated_account_gets_no_email(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    make_user(db_session, is_active=False)

    assert forgot_password(client).status_code == 202
    assert sent_emails == []
    assert stored_tokens(db_session) == []


def test_only_the_hash_of_the_token_is_stored(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    make_user(db_session)

    token = request_token(client, sent_emails)

    [stored] = stored_tokens(db_session)
    assert stored.token_hash == security.hash_reset_token(token)
    assert token not in stored.token_hash


def test_the_link_expires_1_hour_after_it_is_created(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    make_user(db_session)
    before = datetime.now(UTC)

    request_token(client, sent_emails)

    [stored] = stored_tokens(db_session)
    assert (
        before + timedelta(hours=1) <= stored.expires_at <= datetime.now(UTC) + timedelta(hours=1)
    )


def test_a_valid_link_replaces_the_password_and_ends_every_session(
    app: FastAPI, client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    user = make_user(db_session, must_change_password=True)
    other_device = TestClient(app, base_url="https://testserver")
    log_in(other_device)
    token = request_token(client, sent_emails)

    assert reset_password(client, token).status_code == 204

    assert other_device.get("/api/auth/me").status_code == 401
    assert user.must_change_password is False
    assert log_in(client, password=PASSWORD).status_code == 401
    assert log_in(client, password=NEW_PASSWORD).status_code == 200


def assert_rejected_and_nothing_changed(
    response: Response, db_session: Session, user_id: int, password_hash: str
) -> None:
    assert response.status_code == 400
    assert response.json() == {
        "code": "invalid_reset_link",
        "message": "Invalid or expired link.",
        "details": None,
    }
    stored = db_session.execute(
        text("SELECT password_hash, token_version FROM users WHERE id = :id"), {"id": user_id}
    ).one()
    assert tuple(stored) == (password_hash, 0)


def test_a_used_link_stops_working(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    user = make_user(db_session)
    token = request_token(client, sent_emails)
    reset_password(client, token)
    response = reset_password(client, token, "yet another passphrase")

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_reset_link"
    assert log_in(client, password=NEW_PASSWORD).status_code == 200
    assert user.token_version == 1


def test_an_expired_link_is_rejected_and_changes_nothing(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    user = make_user(db_session)
    token = request_token(client, sent_emails)
    db_session.execute(
        text("UPDATE password_reset_tokens SET expires_at = now() - interval '1 second'")
    )

    response = reset_password(client, token)

    assert_rejected_and_nothing_changed(response, db_session, user.id, user.password_hash)


def test_a_newer_link_supersedes_the_older_one(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    user = make_user(db_session)
    old_token = request_token(client, sent_emails)
    new_token = request_token(client, sent_emails)

    response = reset_password(client, old_token)

    assert_rejected_and_nothing_changed(response, db_session, user.id, user.password_hash)
    assert reset_password(client, new_token).status_code == 204


@pytest.mark.usefixtures("sent_emails")
def test_an_unknown_token_is_rejected(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session)

    response = reset_password(client, "not-a-token")

    assert_rejected_and_nothing_changed(response, db_session, user.id, user.password_hash)


def test_a_link_of_a_user_deactivated_since_is_rejected(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    user = make_user(db_session)
    token = request_token(client, sent_emails)
    user.is_active = False
    db_session.flush()

    response = reset_password(client, token)

    assert_rejected_and_nothing_changed(response, db_session, user.id, user.password_hash)


def test_an_invalid_new_password_gets_400_and_the_link_still_works(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    make_user(db_session)
    token = request_token(client, sent_emails)

    response = reset_password(client, token, "short")

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_password"
    assert reset_password(client, token).status_code == 204


def test_with_smtp_host_empty_the_feature_is_not_ready_and_nothing_is_stored(
    client: TestClient,
    db_session: Session,
    sent_emails: list[EmailMessage],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(settings, "smtp_host", "")
    make_user(db_session)

    with caplog.at_level(logging.WARNING, logger="src.accounts.service"):
        response = forgot_password(client)

    assert response.status_code == 409
    assert response.json()["code"] == "feature_not_ready"
    # The endpoint is public: the setting is named only in the log.
    assert "SMTP_HOST" not in response.json()["message"]
    assert any("SMTP_HOST" in message for message in caplog.messages)
    assert sent_emails == []
    assert stored_tokens(db_session) == []


def test_with_the_feature_off_both_endpoints_answer_404_and_the_options_say_so(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    make_user(db_session)
    db_session.get_one(FeatureToggle, "password_reset_email").enabled = False
    db_session.flush()

    forgot = forgot_password(client)
    reset = reset_password(client, "any-token")

    assert (forgot.status_code, forgot.json()["code"]) == (404, "feature_disabled")
    assert (reset.status_code, reset.json()["code"]) == (404, "feature_disabled")
    assert client.get("/api/auth/options").json() == {"password_reset_enabled": False}
    assert stored_tokens(db_session) == []


def test_an_smtp_failure_is_logged_and_the_response_is_unchanged(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    sent_emails: list[EmailMessage],
    caplog: pytest.LogCaptureFixture,
) -> None:
    user = make_user(db_session)

    def fail(message: EmailMessage) -> None:
        raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setattr(service.smtp, "send_email", fail)

    with caplog.at_level(logging.ERROR, logger="src.accounts.service"):
        response = forgot_password(client)

    assert response.status_code == 202
    assert f"Password reset email to user {user.id} failed" in caplog.messages


def test_events_are_logged_with_user_and_ip_but_never_the_token_or_password(
    client: TestClient,
    db_session: Session,
    sent_emails: list[EmailMessage],
    caplog: pytest.LogCaptureFixture,
) -> None:
    user = make_user(db_session)

    with caplog.at_level(logging.DEBUG):
        token = request_token(client, sent_emails)
        reset_password(client, token)

    assert f"Password reset link created for user {user.id} from testclient" in caplog.messages
    assert f"Password reset by link for user {user.id} from testclient" in caplog.messages
    assert token not in caplog.text
    assert NEW_PASSWORD not in caplog.text


def test_a_reset_locks_the_user_before_the_token_as_a_link_request_does(
    client: TestClient, db_session: Session, sent_emails: list[EmailMessage]
) -> None:
    # Taking the two locks in opposite orders let a reset and a link request deadlock.
    make_user(db_session)
    token = request_token(client, sent_emails)
    locked_tables: list[str] = []

    def record_lock(conn: object, cursor: object, statement: str, *args: object) -> None:
        if "FOR UPDATE" in statement or "FOR NO KEY UPDATE" in statement:
            locked_tables.append(statement.split("FROM ", 1)[1].split()[0])

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", record_lock)
    try:
        assert reset_password(client, token).status_code == 204
    finally:
        event.remove(engine, "before_cursor_execute", record_lock)

    assert locked_tables == ["users", "password_reset_tokens"]


@pytest.mark.parametrize(("smtp_host", "enabled"), [("smtp.example", True), ("", False)])
def test_options_say_whether_password_reset_is_enabled_without_a_session(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, smtp_host: str, enabled: bool
) -> None:
    monkeypatch.setattr(settings, "smtp_host", smtp_host)

    response = client.get("/api/auth/options")

    assert response.status_code == 200
    assert response.json() == {"password_reset_enabled": enabled}
