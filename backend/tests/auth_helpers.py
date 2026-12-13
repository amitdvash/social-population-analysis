"""User and login helpers for tests; the fixtures that use them live in ``conftest.py``."""

from fastapi.testclient import TestClient
from httpx import Response
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.constants import Role
from src.accounts.dao import UserDAO
from src.accounts.models import User

PASSWORD = "correct horse battery"
EMAIL = "researcher@lab.example"
OWNER_EMAIL = "owner@lab.example"

# Production Argon2 costs 50-100 ms per hash by design; tests hash on almost every call.
FAST_PASSWORD_HASH = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=1024, parallelism=1),))


def make_user(
    session: Session,
    *,
    email: str = EMAIL,
    password: str = PASSWORD,
    role: Role = Role.USER,
    is_active: bool = True,
    must_change_password: bool = False,
) -> User:
    return UserDAO(session).create(
        User(
            email=email,
            full_name="Test Researcher",
            password_hash=security.hash_password(password),
            role=role,
            is_active=is_active,
            must_change_password=must_change_password,
        )
    )


def log_in(client: TestClient, email: str = EMAIL, password: str = PASSWORD) -> Response:
    return client.post("/api/auth/login", json={"email": email, "password": password})
