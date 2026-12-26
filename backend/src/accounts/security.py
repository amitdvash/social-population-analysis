import hashlib
import secrets
from datetime import UTC, datetime

import jwt
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from src.accounts.constants import JWT_ALGORITHM, SESSION_LIFETIME
from src.accounts.types import SessionClaims
from src.config import settings

# The nonce size AES-GCM is defined for; a new random one is stored in front of each key.
_NONCE_BYTES = 12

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


def encrypt_llm_key(key: str, *, user_id: int, provider: str) -> bytes:
    """Encrypt a user's LLM API key with ``API_KEYS_SECRET``, for this user and provider only."""
    nonce = secrets.token_bytes(_NONCE_BYTES)
    context = _llm_key_context(user_id, provider)
    return nonce + _llm_key_cipher().encrypt(nonce, key.encode(), context)


def decrypt_llm_key(encrypted_key: bytes, *, user_id: int, provider: str) -> str | None:
    """Return the key, or None if it was encrypted with another secret, user or provider."""
    nonce, ciphertext = encrypted_key[:_NONCE_BYTES], encrypted_key[_NONCE_BYTES:]
    try:
        key = _llm_key_cipher().decrypt(nonce, ciphertext, _llm_key_context(user_id, provider))
    except InvalidTag:
        return None
    return key.decode()


def _llm_key_cipher() -> AESGCM:
    # HKDF turns a secret of any length into the 32 bytes AES-256 takes.
    derivation = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"llm-api-keys")
    return AESGCM(derivation.derive(settings.api_keys_secret.get_secret_value().encode()))


def _llm_key_context(user_id: int, provider: str) -> bytes:
    # Authenticated with the key, so a row copied to another user or provider does not decrypt.
    return f"{user_id}:{provider}".encode()
