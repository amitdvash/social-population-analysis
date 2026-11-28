from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.dependencies import get_current_user, require_admin
from src.accounts.models import User
from tests.accounts.conftest import log_in, make_user


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    """The app plus one ordinary endpoint and one admin endpoint to guard."""

    @app.get("/api/test/protected")
    def protected(user: Annotated[User, Depends(get_current_user)]) -> dict[str, int]:
        return {"user_id": user.id}

    @app.get("/api/test/admin")
    def admin_only(user: Annotated[User, Depends(require_admin)]) -> dict[str, int]:
        return {"user_id": user.id}

    return app


def test_user_with_a_current_password_reaches_protected_endpoints(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session)
    log_in(client)

    assert client.get("/api/test/protected").status_code == 200


def test_first_login_with_a_temporary_password_succeeds_but_flags_it(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, must_change_password=True)

    response = log_in(client)

    assert response.status_code == 200
    assert response.json()["must_change_password"] is True


def test_temporary_password_blocks_every_other_endpoint_with_403(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, must_change_password=True)
    log_in(client)

    response = client.get("/api/test/protected")

    assert response.status_code == 403
    assert response.json()["code"] == "password_change_required"


def test_temporary_password_still_allows_profile_and_logout(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, must_change_password=True)
    log_in(client)

    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204


def test_require_admin_rejects_a_user_with_403(client: TestClient, db_session: Session) -> None:
    make_user(db_session, role=Role.USER)
    log_in(client)

    response = client.get("/api/test/admin")

    assert response.status_code == 403
    assert response.json()["code"] == "admin_required"


def test_require_admin_lets_an_admin_through(client: TestClient, db_session: Session) -> None:
    admin = make_user(db_session, role=Role.ADMIN)
    log_in(client)

    response = client.get("/api/test/admin")

    assert response.status_code == 200
    assert response.json() == {"user_id": admin.id}
