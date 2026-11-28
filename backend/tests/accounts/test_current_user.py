import jwt
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.constants import JWT_ALGORITHM, SESSION_COOKIE_NAME
from src.config import settings
from tests.accounts.conftest import EMAIL, log_in, make_user


def test_me_returns_the_logged_in_users_profile(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session)
    log_in(client)

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json() == {
        "id": user.id,
        "email": EMAIL,
        "full_name": "Test Researcher",
        "role": "user",
        "must_change_password": False,
    }


def test_me_without_a_session_gets_401(client: TestClient) -> None:
    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


def test_token_signed_with_another_secret_gets_401(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session)
    forged = jwt.encode(
        {"sub": str(user.id), "ver": 0, "exp": 9999999999},
        "not-the-server-secret-but-just-as-long",
        algorithm=JWT_ALGORITHM,
    )
    client.cookies.set(SESSION_COOKIE_NAME, forged)

    assert client.get("/api/auth/me").status_code == 401


def test_session_of_a_user_deactivated_after_login_gets_401(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session)
    log_in(client)

    user.is_active = False
    db_session.flush()

    assert client.get("/api/auth/me").status_code == 401


def test_session_with_a_stale_token_version_gets_401(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session)
    log_in(client)

    user.token_version += 1
    db_session.flush()

    assert client.get("/api/auth/me").status_code == 401


def test_decode_rejects_a_token_without_the_version_claim(db_session: Session) -> None:
    user = make_user(db_session)
    token = jwt.encode(
        {"sub": str(user.id), "exp": 9999999999},
        settings.jwt_secret.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )

    assert security.decode_session_token(token) is None
