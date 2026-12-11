import logging
from datetime import UTC, datetime

from email_validator import EmailNotValidError, validate_email
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.accounts import security
from src.accounts.constants import (
    EMAIL_MAX_LENGTH,
    FULL_NAME_MAX_LENGTH,
    PASSWORD_ASCII_ONLY_MESSAGE,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    Role,
)
from src.accounts.dao import UserDAO
from src.accounts.exceptions import (
    EmailTakenError,
    InvalidAccountFieldError,
    InvalidCredentialsError,
    InvalidPasswordError,
    LastActiveAdminError,
    UserNotFoundError,
    WrongPasswordError,
)
from src.accounts.models import User
from src.accounts.types import SessionClaims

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
