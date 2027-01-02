from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from src.accounts.constants import (
    EMAIL_MAX_LENGTH,
    FULL_NAME_MAX_LENGTH,
    LLM_KEY_SHOWN_CHARACTERS,
    LLM_PROVIDER_MAX_LENGTH,
    Role,
)
from src.clients.llm.listed import MODEL_LABEL_MAX_LENGTH, MODEL_NAME_MAX_LENGTH
from src.clients.postgres import Base


class User(Base):
    """A person who can log in. Never hard-deleted, so data they own keeps a valid owner."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({', '.join(repr(role.value) for role in Role)})", name="role"),
        # Emails are compared case-insensitively by storing them lowercase.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )
    # Load created_at from the INSERT's RETURNING, so it is set right after a flush.
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), unique=True)
    full_name: Mapped[str] = mapped_column(String(FULL_NAME_MAX_LENGTH))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(default=True)
    must_change_password: Mapped[bool]
    # Bumped to invalidate every session issued before, without a token blocklist.
    token_version: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordResetToken(Base):
    """A "forgot password" link sent by email; only the SHA-256 hash of its token is kept."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LlmApiKey(Base):
    """A user's own API key for one LLM provider, encrypted (``security.encrypt_llm_key``)."""

    __tablename__ = "llm_api_keys"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    # A name in clients.llm.registry.PROVIDERS.
    provider: Mapped[str] = mapped_column(String(LLM_PROVIDER_MAX_LENGTH), primary_key=True)
    encrypted_key: Mapped[bytes] = mapped_column(LargeBinary)
    # Kept in the clear, so showing the masked key does not decrypt it. Empty for a short key.
    last_characters: Mapped[str] = mapped_column(String(LLM_KEY_SHOWN_CHARACTERS))


class AddedLlmModel(Base):
    """A provider's model that a user turned on for themselves, besides those on for everyone."""

    __tablename__ = "added_llm_models"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    # A name in clients.llm.registry.PROVIDERS.
    provider: Mapped[str] = mapped_column(String(LLM_PROVIDER_MAX_LENGTH), primary_key=True)
    # The provider's own name for it.
    model: Mapped[str] = mapped_column(String(MODEL_NAME_MAX_LENGTH), primary_key=True)
    # As the provider listed it, so it still has a name once it leaves the provider's list.
    label: Mapped[str] = mapped_column(String(MODEL_LABEL_MAX_LENGTH))


class HiddenLlmModel(Base):
    """A model that is on for everyone, and that a user turned off for themselves."""

    __tablename__ = "hidden_llm_models"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    # A name in clients.llm.registry.PROVIDERS.
    provider: Mapped[str] = mapped_column(String(LLM_PROVIDER_MAX_LENGTH), primary_key=True)
    # The provider's own name for it.
    model: Mapped[str] = mapped_column(String(MODEL_NAME_MAX_LENGTH), primary_key=True)
