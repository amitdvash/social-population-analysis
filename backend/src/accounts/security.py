import hashlib
import secrets
from datetime import UTC, datetime

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from src.accounts.constants import JWT_ALGORITHM, SESSION_LIFETIME
from src.accounts.types import SessionClaims
from src.config import settings

_password_hash = PasswordHash((Argon2Hasher(),))

# Verified when the email is unknown or inactive, so a failed login takes as long as a
# wrong password for a real account and response time does not reveal which emails exist.
DUMMY_HASH = _password_hash.hash("dummy password used only for timing")


def hash_password(password: str) -> str:
    """Return the Argon2 hash to store for a password."""
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against a stored hash."""
    return _password_hash.verify(password, password_hash)


def new_reset_token() -> str:
    """Return a random token for a password reset link: 32 bytes, URL-safe."""
    return secrets.token_urlsafe(32)


def hash_reset_token(token: str) -> str:
    """Return the SHA-256 hex digest stored for a reset token in place of the token."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_session_token(user_id: int, token_version: int) -> str:
    """Sign a session token for the user, valid for ``SESSION_LIFETIME``."""
    claims = {
        "sub": str(user_id),
        "ver": token_version,
        "exp": datetime.now(UTC) + SESSION_LIFETIME,
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_session_token(token: str) -> SessionClaims | None:
    """Return the claims of a valid, unexpired token, or None for any invalid token."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "ver", "exp"]},
        )
        return SessionClaims(user_id=int(claims["sub"]), token_version=claims["ver"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None
