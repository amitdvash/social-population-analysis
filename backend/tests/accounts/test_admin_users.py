import logging
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.constants import Role
from src.accounts.dao import UserDAO
from src.accounts.models import User
from tests.auth_helpers import EMAIL, PASSWORD, log_in, make_user

ADMIN_EMAIL = "admin@lab.example"
TEMPORARY_PASSWORD = "a temporary passphrase"
USER_OUT_FIELDS = {
    "id",
    "email",
    "full_name",
    "role",
    "is_active",
    "must_change_password",
    "created_at",
    "last_login_at",
}


@pytest.fixture
def admin(client: TestClient, db_session: Session) -> User:
    """An admin, logged in on ``client``."""
    user = make_user(db_session, email=ADMIN_EMAIL, role=Role.ADMIN)
    log_in(client, ADMIN_EMAIL)
    return user


def new_client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="https://testserver")


def create(client: TestClient, **fields: Any) -> Any:
    body = {
        "email": "new@lab.example",
        "full_name": "New Researcher",
        "role": "user",
        "temporary_password": TEMPORARY_PASSWORD,
    } | fields
    return client.post("/api/admin/users", json=body)


def test_create_user_requires_a_password_change(
    client: TestClient, admin: User, db_session: Session
) -> None:
    response = create(client, email="  New@Lab.Example ", full_name="  New Researcher ")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == USER_OUT_FIELDS
    assert body["email"] == "new@lab.example"
    assert body["full_name"] == "New Researcher"
    assert body["role"] == "user"
    assert body["is_active"] is True
    assert body["must_change_password"] is True
    assert body["last_login_at"] is None
    created = db_session.get(User, body["id"])
    assert created is not None
    assert security.verify_password(TEMPORARY_PASSWORD, created.password_hash)


def test_created_user_logs_in_with_the_temporary_password_and_must_change_it(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    create(client)
    researcher = new_client(app)

    login = log_in(researcher, "new@lab.example", TEMPORARY_PASSWORD)

    assert login.status_code == 200
    assert login.json()["must_change_password"] is True


def test_create_user_with_an_existing_email_returns_409_and_creates_nothing(
    client: TestClient, admin: User
) -> None:
    assert create(client).status_code == 201

    response = create(client, email="NEW@lab.example", full_name="Someone Else")

    assert response.status_code == 409
    assert response.json()["code"] == "email_taken"
    assert client.get("/api/admin/users").json()["total"] == 2


def let_a_concurrent_request_take_the_email(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the duplicate check miss, as when another request commits the email right after it."""
    monkeypatch.setattr(UserDAO, "get_by_email", lambda self, email: None)


def test_create_user_racing_for_the_same_email_returns_409(
    client: TestClient, admin: User, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_user(db_session, email="new@lab.example")
    let_a_concurrent_request_take_the_email(monkeypatch)

    response = create(client)

    assert response.status_code == 409
    assert response.json()["code"] == "email_taken"


@pytest.mark.parametrize(
    "fields",
    [
        {"email": "not-an-email"},
        {"email": "a" * 250 + "@lab.example"},
        {"full_name": "   "},
        {"full_name": "x" * 101},
        {"role": "superuser"},
        {"temporary_password": "short"},
        {"temporary_password": "x" * 129},
        {"temporary_password": "סיסמה-ארוכה-בעברית"},
    ],
)
def test_create_user_with_an_invalid_field_returns_422(
    client: TestClient, admin: User, fields: dict[str, str]
) -> None:
    response = create(client, **fields)

    assert response.status_code == 422
    assert response.json()["details"][0]["field"] == next(iter(fields))


def test_create_user_with_the_email_as_password_returns_400(
    client: TestClient, admin: User
) -> None:
    response = create(
        client, email="long.name@lab.example", temporary_password="Long.Name@lab.example"
    )

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_password"


def test_list_hides_deactivated_users_unless_asked(
    client: TestClient, admin: User, db_session: Session
) -> None:
    active = make_user(db_session)
    inactive = make_user(db_session, email="gone@lab.example", is_active=False)

    default = client.get("/api/admin/users").json()
    everyone = client.get("/api/admin/users", params={"include_inactive": True}).json()

    assert [user["id"] for user in default["items"]] == [admin.id, active.id]
    assert default["total"] == 2
    assert [user["id"] for user in everyone["items"]] == [admin.id, active.id, inactive.id]
    assert set(everyone["items"][0]) == USER_OUT_FIELDS
    assert everyone["items"][0]["last_login_at"] is not None


def test_list_is_paginated(client: TestClient, admin: User, db_session: Session) -> None:
    users = [make_user(db_session, email=f"user{number}@lab.example") for number in range(3)]

    response = client.get("/api/admin/users", params={"page": 2, "page_size": 2})

    body = response.json()
    assert (body["total"], body["page"], body["page_size"]) == (4, 2, 2)
    assert [user["id"] for user in body["items"]] == [users[1].id, users[2].id]


def test_edit_email_name_and_role_applies_from_the_next_request(
    app: FastAPI, client: TestClient, admin: User, db_session: Session
) -> None:
    user = make_user(db_session)
    researcher = new_client(app)
    log_in(researcher)

    response = client.patch(
        f"/api/admin/users/{user.id}",
        json={"email": " Moved@Lab.Example", "full_name": " Renamed ", "role": "admin"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "moved@lab.example"
    assert response.json()["full_name"] == "Renamed"
    assert response.json()["role"] == "admin"
    me = researcher.get("/api/auth/me").json()
    assert (me["email"], me["full_name"], me["role"]) == ("moved@lab.example", "Renamed", "admin")
    assert researcher.get("/api/admin/users").status_code == 200


def test_edit_to_another_users_email_returns_409(
    client: TestClient, admin: User, db_session: Session
) -> None:
    user = make_user(db_session)

    response = client.patch(f"/api/admin/users/{user.id}", json={"email": ADMIN_EMAIL.upper()})

    assert response.status_code == 409
    assert user.email == EMAIL


def test_edit_racing_for_the_same_email_returns_409(
    client: TestClient, admin: User, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user(db_session)
    make_user(db_session, email="taken@lab.example")
    let_a_concurrent_request_take_the_email(monkeypatch)

    response = client.patch(f"/api/admin/users/{user.id}", json={"email": "taken@lab.example"})

    assert response.status_code == 409
    assert response.json()["code"] == "email_taken"


def test_edit_with_an_invalid_field_returns_422(
    client: TestClient, admin: User, db_session: Session
) -> None:
    user = make_user(db_session)

    response = client.patch(f"/api/admin/users/{user.id}", json={"role": "owner"})

    assert response.status_code == 422


def test_deactivated_user_loses_sessions_and_cannot_log_in(
    app: FastAPI, client: TestClient, admin: User, db_session: Session
) -> None:
    user = make_user(db_session)
    researcher = new_client(app)
    log_in(researcher)

    response = client.patch(f"/api/admin/users/{user.id}", json={"is_active": False})

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert researcher.get("/api/auth/me").status_code == 401
    assert log_in(new_client(app)).status_code == 401


def test_reactivated_user_logs_in_with_the_existing_password(
    app: FastAPI, client: TestClient, admin: User, db_session: Session
) -> None:
    user = make_user(db_session, is_active=False)

    response = client.patch(f"/api/admin/users/{user.id}", json={"is_active": True})

    assert response.json()["is_active"] is True
    assert log_in(new_client(app)).status_code == 200


def test_reset_password_revokes_sessions_and_forces_a_change(
    app: FastAPI, client: TestClient, admin: User, db_session: Session
) -> None:
    user = make_user(db_session)
    researcher = new_client(app)
    log_in(researcher)

    response = client.post(
        f"/api/admin/users/{user.id}/reset-password",
        json={"temporary_password": TEMPORARY_PASSWORD},
    )

    assert response.status_code == 204
    assert user.must_change_password is True
    assert researcher.get("/api/auth/me").status_code == 401
    assert log_in(researcher, password=PASSWORD).status_code == 401
    login = log_in(researcher, password=TEMPORARY_PASSWORD)
    assert login.json()["must_change_password"] is True


@pytest.mark.parametrize(("password", "status_code"), [("short", 422), (EMAIL.upper(), 400)])
def test_reset_password_applies_the_password_rules(
    client: TestClient, admin: User, db_session: Session, password: str, status_code: int
) -> None:
    user = make_user(db_session)

    response = client.post(
        f"/api/admin/users/{user.id}/reset-password", json={"temporary_password": password}
    )

    assert response.status_code == status_code
    assert security.verify_password(PASSWORD, user.password_hash)


@pytest.mark.parametrize("change", [{"is_active": False}, {"role": "user"}])
def test_the_only_active_admin_cannot_remove_themselves(
    client: TestClient, admin: User, db_session: Session, change: dict[str, object]
) -> None:
    make_user(db_session, email="old-admin@lab.example", role=Role.ADMIN, is_active=False)

    response = client.patch(f"/api/admin/users/{admin.id}", json=change)

    assert response.status_code == 400
    assert response.json()["code"] == "last_active_admin"
    assert (admin.role, admin.is_active) == (Role.ADMIN, True)


def test_an_admin_can_step_down_while_another_admin_is_active(
    client: TestClient, admin: User, db_session: Session
) -> None:
    make_user(db_session, email="second-admin@lab.example", role=Role.ADMIN)

    response = client.patch(f"/api/admin/users/{admin.id}", json={"role": "user"})

    assert response.status_code == 200
    assert client.get("/api/admin/users").status_code == 403


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PATCH", "/api/admin/users/{id}", {"full_name": "Nobody"}),
        (
            "POST",
            "/api/admin/users/{id}/reset-password",
            {"temporary_password": TEMPORARY_PASSWORD},
        ),
    ],
)
def test_unknown_user_id_returns_404(
    client: TestClient, admin: User, method: str, path: str, body: dict[str, str]
) -> None:
    response = client.request(method, path.format(id=admin.id + 1000), json=body)

    assert response.status_code == 404
    assert response.json()["code"] == "user_not_found"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/admin/users", None),
        ("POST", "/api/admin/users", {}),
        ("PATCH", "/api/admin/users/1", {}),
        ("POST", "/api/admin/users/1/reset-password", {}),
    ],
)
def test_a_user_who_is_not_an_admin_gets_403(
    client: TestClient,
    db_session: Session,
    method: str,
    path: str,
    body: dict[str, str] | None,
) -> None:
    make_user(db_session)
    log_in(client)

    response = client.request(method, path, json=body)

    assert response.status_code == 403
    assert response.json()["code"] == "admin_required"


def test_admin_actions_are_logged_without_passwords(
    client: TestClient, admin: User, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    user_id = create(client).json()["id"]
    client.patch(f"/api/admin/users/{user_id}", json={"full_name": "Renamed"})
    client.post(
        f"/api/admin/users/{user_id}/reset-password",
        json={"temporary_password": "another temporary one"},
    )

    assert f"Admin {admin.id} created user {user_id} as user from testclient" in caplog.text
    assert f"Admin {admin.id} updated user {user_id} (full_name) from testclient" in caplog.text
    assert f"Admin {admin.id} reset the password of user {user_id} from testclient" in caplog.text
    assert TEMPORARY_PASSWORD not in caplog.text
    assert "another temporary one" not in caplog.text
