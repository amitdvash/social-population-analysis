import logging
import smtplib
from collections.abc import Iterable
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import formataddr
from typing import Literal
from urllib.parse import urlencode

from email_validator import EmailNotValidError, validate_email
from psycopg.errors import UniqueViolation
from pydantic import SecretStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.constants import (
    APP_NAME,
    EMAIL_MAX_LENGTH,
    FULL_NAME_MAX_LENGTH,
    LLM_KEY_MAX_LENGTH,
    LLM_KEY_MIN_LENGTH_TO_SHOW_END,
    LLM_KEY_SHOWN_CHARACTERS,
    PASSWORD_ASCII_ONLY_MESSAGE,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    PASSWORD_RESET_FEATURE,
    RESET_EMAIL_BODY,
    RESET_EMAIL_SUBJECT,
    RESET_LINK_LIFETIME,
    Role,
)
from src.accounts.dao import (
    AddedLlmModelDAO,
    HiddenLlmModelDAO,
    LlmApiKeyDAO,
    PasswordResetTokenDAO,
    UserDAO,
)
from src.accounts.exceptions import (
    EmailTakenError,
    InvalidAccountFieldError,
    InvalidCredentialsError,
    InvalidLlmKeyError,
    InvalidPasswordError,
    InvalidResetLinkError,
    LastActiveAdminError,
    LlmKeyNotNeededError,
    LlmModelNotOfferedError,
    UnknownLlmProviderError,
    UnreadableLlmKeyError,
    UserNotFoundError,
    WrongPasswordError,
)
from src.accounts.models import PasswordResetToken, User
from src.accounts.types import (
    LlmKeyStatus,
    LlmModelList,
    LlmModelStatus,
    LlmProviderName,
    LlmUsageStatus,
    PasswordResetEmail,
    SessionClaims,
)
from src.clients import smtp
from src.clients.llm.base import LLMProvider
from src.clients.llm.exceptions import LLMKeyMissingError, LLMKeyRejectedError, LLMRequestError
from src.clients.llm.registry import (
    PROVIDERS,
    available_models,
    describe_model,
    get_provider,
    is_allowed_outside,
)
from src.clients.llm.types import ListedModel, OfferedModel
from src.config import settings
from src.features import status as feature_status
from src.features.constants import FeatureStatus
from src.features.exceptions import FeatureNotReadyError

logger = logging.getLogger(__name__)


def normalize_email(email: str) -> str:
    """Trim and lowercase an email, the form it is stored and compared in."""
    return email.strip().lower()


def authenticate(session: Session, email: str, password: str, client_ip: str | None) -> User:
    """Return the active user with this email and password, and record the login.

    Raises:
        InvalidCredentialsError: for a wrong password, an unknown email or a deactivated
            account alike, so the caller cannot tell which emails exist.
    """
    user = UserDAO(session).get_by_email(normalize_email(email))
    if user is None or not user.is_active:
        security.verify_password(password, security.DUMMY_HASH)
        logger.warning("Failed login from %s", client_ip)
        raise InvalidCredentialsError()
    if not security.verify_password(password, user.password_hash):
        logger.warning("Failed login for user %s from %s", user.id, client_ip)
        raise InvalidCredentialsError()

    user.last_login_at = datetime.now(UTC)
    session.commit()
    logger.info("Login by user %s from %s", user.id, client_ip)
    return user


def get_session_user(session: Session, claims: SessionClaims) -> User | None:
    """Return the user a session belongs to, or None if the session no longer counts.

    A session stops counting when its user is deactivated or its token version is
    behind the user's, which is how password changes revoke older sessions.
    """
    user = UserDAO(session).get(claims.user_id)
    if user is None or not user.is_active or user.token_version != claims.token_version:
        return None
    return user


def change_password(
    session: Session, user: User, current_password: str, new_password: str, client_ip: str | None
) -> User:
    """Replace the user's password and revoke every session issued before.

    Raises:
        WrongPasswordError: ``current_password`` is wrong.
        InvalidPasswordError: ``new_password`` breaks the password rules.
    """
    if not security.verify_password(current_password, user.password_hash):
        raise WrongPasswordError()
    if new_password == current_password:
        # Otherwise the forced change of a temporary password could keep the same one.
        raise InvalidPasswordError("The new password must differ from the current one.")
    validate_new_password(new_password, user.email)

    UserDAO(session).replace_password(
        user, security.hash_password(new_password), must_change_password=False
    )
    session.commit()
    logger.info("Password changed by user %s from %s", user.id, client_ip)
    return user


def request_password_reset(
    session: Session, email: str, client_ip: str | None
) -> PasswordResetEmail | None:
    """Create a reset link for the active account with this email, and return it to send.

    Returns None, and the caller answers the same, when the email is unknown or the
    account is deactivated. A new link makes the user's older unused ones expire.

    Raises:
        FeatureNotReadyError: email cannot go out (no ``SMTP_HOST``). The endpoint is
            public, so the error names no setting; the log and Admin › Features do.
    """
    state = feature_status.get_state(session, PASSWORD_RESET_FEATURE)
    if state.status is not FeatureStatus.READY:
        logger.warning(
            "Password reset requested from %s, but the feature is not ready: %s",
            client_ip,
            state.reason,
        )
        raise FeatureNotReadyError(state.feature.name, None)
    users = UserDAO(session)
    user = users.get_by_email(normalize_email(email))
    if user is None or not user.is_active:
        logger.info("Password reset requested for no active account from %s", client_ip)
        return None
    # Locked, so two requests at once cannot both leave a valid link.
    users.get_for_update(user.id)

    now = datetime.now(UTC)
    token = security.new_reset_token()
    tokens = PasswordResetTokenDAO(session)
    tokens.expire_unused(user.id, now)
    tokens.create(
        PasswordResetToken(
            user_id=user.id,
            token_hash=security.hash_reset_token(token),
            expires_at=now + RESET_LINK_LIFETIME,
        )
    )
    session.commit()
    logger.info("Password reset link created for user %s from %s", user.id, client_ip)
    # A fragment, not a query: browsers never send it, so the token stays out of the nginx
    # access log and the Referer header.
    link = f"{settings.public_base_url.rstrip('/')}/reset-password#{urlencode({'token': token})}"
    return PasswordResetEmail(
        user_id=user.id, email=user.email, full_name=user.full_name, link=SecretStr(link)
    )


def send_password_reset_email(reset: PasswordResetEmail) -> None:
    """Email a reset link; a failure is logged, since the request was already answered."""
    message = EmailMessage()
    message["Subject"] = RESET_EMAIL_SUBJECT
    message["From"] = formataddr((APP_NAME, settings.smtp_user))
    message["To"] = reset.email
    message.set_content(
        RESET_EMAIL_BODY.format(
            full_name=reset.full_name, app_name=APP_NAME, link=reset.link.get_secret_value()
        )
    )
    try:
        smtp.send_email(message)
    except (smtplib.SMTPException, OSError):
        # Runs after the response, so nobody else would see it; the admin reset is the
        # fallback.
        logger.exception("Password reset email to user %s failed", reset.user_id)
        return
    logger.info("Password reset email sent to user %s", reset.user_id)


def reset_password_with_link(
    session: Session, token: str, new_password: str, client_ip: str | None
) -> None:
    """Set a new password from a reset link, use the link up and revoke every session.

    Raises:
        InvalidResetLinkError: the link is unknown, expired, used, superseded, or its user
            is deactivated; nothing changes.
        InvalidPasswordError: ``new_password`` breaks the password rules; the link still works.
    """
    tokens = PasswordResetTokenDAO(session)
    token_hash = security.hash_reset_token(token)
    found = tokens.get_by_hash(token_hash)
    users = UserDAO(session)
    # The user row is locked before the token row, the order request_password_reset uses, so
    # a reset and a new link request for the same user cannot deadlock. The token is read
    # again under the lock, since another request may have used or expired it meanwhile.
    user = users.get_for_update(found.user_id) if found else None
    reset_token = tokens.get_by_hash_for_update(token_hash) if found else None
    now = datetime.now(UTC)
    if (
        reset_token is None
        or reset_token.used_at is not None
        or reset_token.expires_at <= now
        or user is None
        or not user.is_active
    ):
        logger.warning("Invalid password reset link from %s", client_ip)
        raise InvalidResetLinkError()
    validate_new_password(new_password, user.email)

    reset_token.used_at = now
    users.replace_password(user, security.hash_password(new_password), must_change_password=False)
    session.commit()
    logger.info("Password reset by link for user %s from %s", user.id, client_ip)


def create_first_admin(session: Session, email: str, full_name: str, password: str) -> User:
    """Create an admin account with a password the operator chose.

    Raises:
        InvalidAccountFieldError: the email or full name breaks the field rules.
        EmailTakenError: a user with this email exists; nothing is created.
        InvalidPasswordError: the password breaks the password rules.
    """
    email = validate_new_email(email)
    full_name = validate_full_name(full_name)
    dao = UserDAO(session)
    if dao.get_by_email(email) is not None:
        raise EmailTakenError()
    validate_new_password(password, email)

    user = dao.create(
        User(
            email=email,
            full_name=full_name,
            password_hash=security.hash_password(password),
            role=Role.ADMIN,
            # The operator typed this password themselves; it is not a temporary one.
            must_change_password=False,
        )
    )
    session.commit()
    logger.info("First admin created: user %s", user.id)
    return user


def validate_new_email(email: str) -> str:
    """Return the email in its stored form, or raise ``InvalidAccountFieldError``."""
    email = normalize_email(email)
    if len(email) > EMAIL_MAX_LENGTH:
        raise InvalidAccountFieldError(f"The email must be at most {EMAIL_MAX_LENGTH} characters.")
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError as error:
        raise InvalidAccountFieldError(f"Invalid email: {error}") from error
    return email


def validate_full_name(full_name: str) -> str:
    """Return the trimmed full name, or raise ``InvalidAccountFieldError``."""
    full_name = full_name.strip()
    if not 1 <= len(full_name) <= FULL_NAME_MAX_LENGTH:
        raise InvalidAccountFieldError(
            f"The full name must be 1-{FULL_NAME_MAX_LENGTH} characters."
        )
    return full_name


def validate_new_password(password: str, email: str) -> None:
    """Raise ``InvalidPasswordError`` if a new password breaks the password rules.

    Only new passwords are checked; login accepts whatever was saved before.
    """
    validate_password_format(password)
    if password.strip().lower() == normalize_email(email):
        raise InvalidPasswordError("The password must differ from the email.")


def validate_password_format(password: str) -> str:
    """Return the password if its characters and length are allowed for a new one.

    Raises:
        InvalidPasswordError: the password breaks those rules.
    """
    if not all(" " <= char <= "~" for char in password):
        raise InvalidPasswordError(PASSWORD_ASCII_ONLY_MESSAGE)
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise InvalidPasswordError(
            f"The password must be {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters."
        )
    return password


# Admin user management. The request schemas already applied the field rules (format,
# length, role), so these functions check only what needs the database or another field.


def list_users(
    session: Session, page: int, page_size: int, *, include_inactive: bool
) -> tuple[list[User], int]:
    """Return one page of users ordered by id, and the total; deactivated ones only if asked."""
    return UserDAO(session).page_users(page, page_size, include_inactive=include_inactive)


def create_user(
    session: Session,
    admin: User,
    email: str,
    full_name: str,
    role: Role,
    temporary_password: str,
    client_ip: str | None,
) -> User:
    """Create a user who must replace the temporary password at first login.

    Raises:
        EmailTakenError: a user with this email exists; nothing is created.
        InvalidPasswordError: the password breaks the password rules, e.g. equals the email.
    """
    dao = UserDAO(session)
    if dao.get_by_email(email) is not None:
        raise EmailTakenError()
    validate_new_password(temporary_password, email)

    try:
        user = dao.create(
            User(
                email=email,
                full_name=full_name,
                password_hash=security.hash_password(temporary_password),
                role=role,
                must_change_password=True,
            )
        )
    except IntegrityError as exc:
        # Another request created this email after the check above; the email is the
        # table's only unique constraint besides the key.
        session.rollback()
        if isinstance(exc.orig, UniqueViolation):
            raise EmailTakenError() from exc
        raise
    session.commit()
    logger.info("Admin %s created user %s as %s from %s", admin.id, user.id, role, client_ip)
    return user


def update_user(
    session: Session,
    admin: User,
    user_id: int,
    *,
    email: str | None,
    full_name: str | None,
    role: Role | None,
    is_active: bool | None,
    client_ip: str | None,
) -> User:
    """Change the given fields of a user; None leaves a field as it is.

    Deactivating revokes the user's sessions. Changes to the role and the other fields
    take effect on the user's next request, which reloads the user.

    Raises:
        UserNotFoundError: no user with this id.
        LastActiveAdminError: the change would leave no active admin.
        EmailTakenError: another user has the new email.
    """
    dao = UserDAO(session)
    removes_an_admin = is_active is False or role == Role.USER
    # Locked before the target row, so two such requests run one after the other and
    # the second counts the admins the first one left.
    locked_admin_ids = dao.lock_active_admin_ids() if removes_an_admin else []
    user = dao.get_for_update(user_id)
    if user is None:
        raise UserNotFoundError()
    if (
        removes_an_admin
        and user.role == Role.ADMIN
        and user.is_active
        and not any(admin_id != user.id for admin_id in locked_admin_ids)
    ):
        raise LastActiveAdminError()
    if email is not None and email != user.email and dao.get_by_email(email) is not None:
        raise EmailTakenError()

    changed = []
    if email is not None and email != user.email:
        user.email = email
        changed.append("email")
    if full_name is not None and full_name != user.full_name:
        user.full_name = full_name
        changed.append("full_name")
    if role is not None and role != user.role:
        user.role = role
        changed.append("role")
    if is_active is not None and is_active != user.is_active:
        user.is_active = is_active
        if not is_active:
            user.token_version += 1
        changed.append("is_active")
    try:
        session.commit()
    except IntegrityError as exc:
        # Another request took the new email after the check above. The rollback also
        # releases the row locks, and nothing of this change is saved.
        session.rollback()
        if isinstance(exc.orig, UniqueViolation):
            raise EmailTakenError() from exc
        raise
    # Field names only: the values (e.g. an email) stay out of the logs.
    logger.info(
        "Admin %s updated user %s (%s) from %s",
        admin.id,
        user.id,
        ", ".join(changed) or "no changes",
        client_ip,
    )
    return user


def reset_password(
    session: Session, admin: User, user_id: int, temporary_password: str, client_ip: str | None
) -> None:
    """Give a user a new temporary password, revoke their sessions and force a change.

    Raises:
        UserNotFoundError: no user with this id.
        InvalidPasswordError: the password breaks the password rules, e.g. equals the email.
    """
    dao = UserDAO(session)
    user = dao.get(user_id)
    if user is None:
        raise UserNotFoundError()
    validate_new_password(temporary_password, user.email)

    dao.replace_password(
        user, security.hash_password(temporary_password), must_change_password=True
    )
    session.commit()
    logger.info("Admin %s reset the password of user %s from %s", admin.id, user.id, client_ip)


# Personal LLM API keys. Every function works on one user's own keys, and no log line or
# error holds a key.


def list_llm_keys(session: Session, user: User) -> list[LlmKeyStatus]:
    """Return every allowed provider that needs a key, each with the user's own key masked."""
    saved = LlmApiKeyDAO(session).last_characters_by_provider(user.id)
    return [
        LlmKeyStatus(
            provider=name,
            label=provider.label,
            masked_key=_mask_llm_key(saved[name]) if name in saved else None,
        )
        for name, provider in PROVIDERS.items()
        if provider.needs_api_key and name in settings.llm_providers
    ]


def save_llm_key(
    session: Session, user: User, provider: str, api_key: SecretStr, client_ip: str | None
) -> LlmKeyStatus:
    """Save the user's key for this provider, replacing the one there.

    Raises:
        UnknownLlmProviderError: this installation has no provider of this name.
        LlmKeyNotNeededError: the provider works without a key.
        InvalidLlmKeyError: the value cannot be an API key; a saved key stays as it is.
    """
    label = _provider_that_needs_a_key(provider).label
    key = _validate_llm_key(api_key.get_secret_value())
    shows_end = len(key) >= LLM_KEY_MIN_LENGTH_TO_SHOW_END
    last_characters = key[-LLM_KEY_SHOWN_CHARACTERS:] if shows_end else ""
    LlmApiKeyDAO(session).save(
        user.id,
        provider,
        encrypted_key=security.encrypt_llm_key(key, user_id=user.id, provider=provider),
        last_characters=last_characters,
    )
    session.commit()
    logger.info("LLM key for %s saved by user %s from %s", provider, user.id, client_ip)
    return LlmKeyStatus(provider=provider, label=label, masked_key=_mask_llm_key(last_characters))


def remove_llm_key(session: Session, user: User, provider: str, client_ip: str | None) -> None:
    """Delete the user's key for this provider; without one, nothing changes.

    Raises:
        UnknownLlmProviderError: this installation has no provider of this name.
        LlmKeyNotNeededError: the provider works without a key.
    """
    _provider_that_needs_a_key(provider)
    LlmApiKeyDAO(session).remove(user.id, provider)
    session.commit()
    logger.info("LLM key for %s removed by user %s from %s", provider, user.id, client_ip)


def get_llm_key(session: Session, user_id: int, provider: str) -> SecretStr | None:
    """Return the user's decrypted key for this provider, or None if they saved none.

    Only for sending with ``LLMProvider.complete`` or ``usage``: never store, log or return it.

    Raises:
        UnknownLlmProviderError: this installation has no provider of this name.
        LlmKeyNotNeededError: the provider works without a key.
        UnreadableLlmKeyError: the saved key does not decrypt; the user must enter it again.
    """
    label = _provider_that_needs_a_key(provider).label
    encrypted_key = LlmApiKeyDAO(session).get_encrypted(user_id, provider)
    if encrypted_key is None:
        return None
    key = security.decrypt_llm_key(encrypted_key, user_id=user_id, provider=provider)
    if key is None:
        logger.error(
            "The LLM key of user %s for %s does not decrypt; was API_KEYS_SECRET changed?",
            user_id,
            provider,
        )
        raise UnreadableLlmKeyError(label)
    return SecretStr(key)


def get_llm_usage(session: Session, user: User, provider: str) -> LlmUsageStatus:
    """Return what the provider reports is left on the user's own account there.

    Raises:
        UnknownLlmProviderError: this installation has no provider of this name.
        LlmKeyNotNeededError: the provider works without a key.
        LLMKeyMissingError: the user saved no key for it.
        UnreadableLlmKeyError: the saved key does not decrypt; the user must enter it again.
        LLMKeyRejectedError: the provider does not accept the key.
        LLMUnavailableError: the provider did not report the usage.
    """
    api_key = get_llm_key(session, user.id, provider)
    models = tuple(
        model for name, model in list_chosen_llm_models(session, user) if name == provider
    )
    # Nothing to save: this gives the connection back before the wait for the provider.
    session.commit()
    llm_provider = get_provider(provider)
    if api_key is None:
        raise LLMKeyMissingError(llm_provider.label)
    usage = llm_provider.usage(api_key, [item.model for item in models])
    return LlmUsageStatus(models=models, quotas=usage.quotas, is_paid=usage.is_paid)


# Which models each user chooses from. No admin approves a model: the installation decides only
# which local models there are and which outside providers are allowed.


def list_chosen_llm_models(session: Session, user: User) -> list[tuple[str, OfferedModel]]:
    """Return the models that are on for this user, each with its provider's name.

    First those that are on for everyone, without the ones the user turned off, and then those
    the user turned on.
    """
    hidden = HiddenLlmModelDAO(session).list_for_user(user.id)
    for_everyone = [
        (name, item) for name, item in available_models() if (name, item.model) not in hidden
    ]
    return for_everyone + _list_added_llm_models(session, user)


def list_llm_model_providers() -> list[LlmProviderName]:
    """Return the providers whose models users can turn on and off, local ones included."""
    return [
        LlmProviderName(
            provider=name,
            label=PROVIDERS[name].label,
            sends_posts_out=PROVIDERS[name].sends_posts_out,
        )
        for name in dict.fromkeys(name for name, _ in available_models())
    ]


def _list_added_llm_models(session: Session, user: User) -> list[tuple[str, OfferedModel]]:
    """Return the models the user turned on, each with its provider's name.

    Without those of a provider that is no longer allowed, and those on for everyone since.
    """
    return [
        (row.provider, describe_model(row.provider, row.model, row.label))
        for row in AddedLlmModelDAO(session).list_for_user(user.id)
        if is_allowed_outside(row.provider)
        and all(item.model != row.model for item in PROVIDERS[row.provider].recommended_models)
    ]


def list_llm_models(session: Session, user: User, provider: str) -> LlmModelList:
    """Return a provider's models, with what its own list says of each now.

    When that list cannot be read, the models on for everyone and the user's own are still returned.

    Raises:
        UnknownLlmProviderError: the installation does not offer this provider's models.
    """
    added = [model for name, model in _list_added_llm_models(session, user) if name == provider]
    hidden = HiddenLlmModelDAO(session).list_for_user(user.id)
    code: Literal["missing_key", "not_ready"] | None = None
    reason = None
    listed: list[ListedModel] = []
    try:
        listed = _read_provider_models(session, user, provider)
    except (LLMKeyMissingError, LLMKeyRejectedError, UnreadableLlmKeyError) as error:
        code, reason = "missing_key", error.message
    except LLMRequestError as error:
        code, reason = "not_ready", error.message
    by_name = {item.model: item for item in listed}
    for_everyone = [
        _llm_model_status(
            model,
            by_name.pop(model.model, None),
            is_default=True,
            is_on=(provider, model.model) not in hidden,
        )
        for name, model in available_models()
        if name == provider
    ]
    for_user = [
        _llm_model_status(model, by_name.pop(model.model, None), is_default=False, is_on=True)
        for model in added
    ]
    others = [
        _llm_model_status(
            describe_model(provider, item.model, item.label), item, is_default=False, is_on=False
        )
        for item in _with_room_for_a_prompt(by_name.values())
    ]
    return LlmModelList(
        models=(*for_everyone, *for_user, *others), unavailable_code=code, unavailable_reason=reason
    )


def turn_on_llm_model(session: Session, user: User, provider: str, model: str) -> None:
    """Turn a model on for this user, if it is on for everyone or its provider lists it now.

    Raises:
        UnknownLlmProviderError: the installation does not allow this provider.
        LlmModelNotOfferedError: the provider does not list the model, or it does not fit.
        LLMKeyMissingError, LLMKeyRejectedError, UnreadableLlmKeyError: the list needs the user's
            key, and there is none that works.
        LLMRequestError: the provider's list could not be read.
    """
    if _is_on_for_everyone(provider, model):
        HiddenLlmModelDAO(session).remove(user.id, provider, model)
        session.commit()
        return
    for listed in _with_room_for_a_prompt(_read_provider_models(session, user, provider)):
        if listed.model == model:
            # It may have been on for everyone when the user turned it off.
            HiddenLlmModelDAO(session).remove(user.id, provider, model)
            AddedLlmModelDAO(session).save(user.id, provider, model, listed.label)
            session.commit()
            return
    raise LlmModelNotOfferedError(PROVIDERS[provider].label)


def turn_off_llm_model(session: Session, user: User, provider: str, model: str) -> None:
    """Turn a model off for this user; if it was not on, nothing changes.

    Runs that started with it can still be resumed.
    """
    if _is_on_for_everyone(provider, model):
        HiddenLlmModelDAO(session).save(user.id, provider, model)
    AddedLlmModelDAO(session).remove(user.id, provider, model)
    session.commit()


def _is_on_for_everyone(provider: str, model: str) -> bool:
    return any((name, item.model) == (provider, model) for name, item in available_models())


def _read_provider_models(session: Session, user: User, name: str) -> list[ListedModel]:
    if not is_allowed_outside(name) and all(name != offered for offered, _ in available_models()):
        raise UnknownLlmProviderError()
    provider = get_provider(name)
    api_key = get_llm_key(session, user.id, name) if provider.needs_api_key else None
    # Nothing to save: this gives the connection back before the wait for the provider.
    session.commit()
    return provider.list_models(api_key)


def _with_room_for_a_prompt(listed: Iterable[ListedModel]) -> list[ListedModel]:
    longest = feature_status.longest_prompt_tokens()
    return [item for item in listed if item.max_prompt_tokens >= longest]


def _llm_model_status(
    model: OfferedModel, listed: ListedModel | None, *, is_default: bool, is_on: bool
) -> LlmModelStatus:
    return LlmModelStatus(
        model=model.model,
        label=model.label,
        price=model.price,
        is_tested=model.is_tested,
        is_default=is_default,
        is_on=is_on,
        input_price=listed.input_price if listed else None,
        output_price=listed.output_price if listed else None,
        context_tokens=listed.context_tokens if listed else None,
    )


def _provider_that_needs_a_key(name: str) -> type[LLMProvider]:
    provider = PROVIDERS.get(name)
    if provider is None:
        raise UnknownLlmProviderError()
    if not provider.needs_api_key:
        raise LlmKeyNotNeededError(provider.label)
    if name not in settings.llm_providers:
        raise UnknownLlmProviderError()
    return provider


def _validate_llm_key(key: str) -> str:
    """Return the trimmed key, or raise ``InvalidLlmKeyError``."""
    key = key.strip()
    if not key:
        raise InvalidLlmKeyError("Enter an API key.")
    if len(key) > LLM_KEY_MAX_LENGTH:
        raise InvalidLlmKeyError(f"The API key must be at most {LLM_KEY_MAX_LENGTH} characters.")
    # It is sent in an HTTP header, which takes nothing else.
    if not all("!" <= char <= "~" for char in key):
        raise InvalidLlmKeyError(
            "The API key can have only English letters, numbers and symbols, without spaces."
        )
    return key


def _mask_llm_key(last_characters: str) -> str:
    return f"••••{last_characters}"
