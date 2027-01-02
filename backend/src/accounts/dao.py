from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm.attributes import set_committed_value

from src.accounts.constants import Role
from src.accounts.models import AddedLlmModel, HiddenLlmModel, LlmApiKey, PasswordResetToken, User
from src.shared.dao import BaseDAO


class UserDAO(BaseDAO[User]):
    model = User

    def get_by_email(self, email: str) -> User | None:
        """Return the user with this email; pass it already lowercased."""
        return self.session.scalar(select(User).where(User.email == email))

    def get_for_update(self, user_id: int) -> User | None:
        """Return the user and lock their row against other locks until the transaction ends.

        FOR NO KEY UPDATE, not FOR UPDATE: inserting a row with a foreign key to the user
        (a job, a membership) takes FOR KEY SHARE on it, which FOR UPDATE would block, and
        with the project lock held elsewhere two requests could deadlock.
        """
        return self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update(key_share=True)
            # A user already loaded in this session (e.g. the caller) would otherwise keep
            # the values read before the lock wait, not the ones the lock now protects.
            .execution_options(populate_existing=True)
        )

    def lock_active_admin_ids(self) -> list[int]:
        """Return the ids of the active admins, locked in id order until the transaction ends.

        Two requests that each remove an admin wait for each other here, so the second one
        counts the admins the first one left. Always locked before the target user's row
        (``get_for_update``), so two requests take the locks in the same order.
        """
        return list(
            self.session.scalars(
                select(User.id)
                .where(User.role == Role.ADMIN, User.is_active)
                .order_by(User.id)
                .with_for_update(key_share=True)
            )
        )

    def count_active_admins(self) -> int:
        return (
            self.session.scalar(select(func.count()).where(User.role == Role.ADMIN, User.is_active))
            or 0
        )

    def page_users(
        self, page: int, page_size: int, *, include_inactive: bool
    ) -> tuple[list[User], int]:
        """Return one page of users by id, and the total; only active ones unless asked."""
        where = () if include_inactive else (User.is_active,)
        return self.list_page(page, page_size, order_by=[User.id], where=where)

    def replace_password(
        self, user: User, password_hash: str, *, must_change_password: bool
    ) -> None:
        """Store a new password hash and ``must_change_password``, and bump the token version.

        One UPDATE ... RETURNING, so two changes at the same moment get different token
        versions and only the last one's session survives. Computing the version in
        Python would let both write the same value and both keep their sessions.
        """
        token_version = self.session.execute(
            update(User)
            .where(User.id == user.id)
            .values(
                password_hash=password_hash,
                must_change_password=must_change_password,
                token_version=User.token_version + 1,
            )
            .returning(User.token_version)
            # The values are copied onto the object below, from what the database wrote.
            .execution_options(synchronize_session=False)
        ).scalar_one()
        set_committed_value(user, "password_hash", password_hash)
        set_committed_value(user, "must_change_password", must_change_password)
        set_committed_value(user, "token_version", token_version)


class PasswordResetTokenDAO(BaseDAO[PasswordResetToken]):
    model = PasswordResetToken

    def get_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        """Return the token with this hash, without a lock."""
        return self.session.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )

    def get_by_hash_for_update(self, token_hash: str) -> PasswordResetToken | None:
        """Return the token with this hash, locked so two requests cannot both use it."""
        return self.session.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == token_hash)
            .with_for_update()
            # Values read before the lock wait would otherwise stay on an already loaded row.
            .execution_options(populate_existing=True)
        )

    def expire_unused(self, user_id: int, now: datetime) -> None:
        """Make every unused, unexpired link of the user expire now."""
        self.session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
            .values(expires_at=now)
        )


class LlmApiKeyDAO(BaseDAO[LlmApiKey]):
    model = LlmApiKey

    def last_characters_by_provider(self, user_id: int) -> dict[str, str]:
        """Return the last characters of each of the user's keys, by provider."""
        rows = self.session.execute(
            select(LlmApiKey.provider, LlmApiKey.last_characters).where(
                LlmApiKey.user_id == user_id
            )
        )
        return {provider: last_characters for provider, last_characters in rows}

    def get_encrypted(self, user_id: int, provider: str) -> bytes | None:
        """Return the user's encrypted key for this provider, or None if none is saved."""
        return self.session.scalar(
            select(LlmApiKey.encrypted_key).where(
                LlmApiKey.user_id == user_id, LlmApiKey.provider == provider
            )
        )

    def save(
        self, user_id: int, provider: str, *, encrypted_key: bytes, last_characters: str
    ) -> None:
        """Insert the user's key for this provider, or replace the one there.

        One statement, so two first saves at the same moment do not fail on the primary key.
        """
        values = {"encrypted_key": encrypted_key, "last_characters": last_characters}
        self.session.execute(
            insert(LlmApiKey)
            .values(user_id=user_id, provider=provider, **values)
            .on_conflict_do_update(index_elements=["user_id", "provider"], set_=values)
        )

    def remove(self, user_id: int, provider: str) -> None:
        """Delete the user's key for this provider, if there is one."""
        self.session.execute(
            delete(LlmApiKey).where(LlmApiKey.user_id == user_id, LlmApiKey.provider == provider)
        )


class AddedLlmModelDAO(BaseDAO[AddedLlmModel]):
    model = AddedLlmModel

    def list_for_user(self, user_id: int) -> list[AddedLlmModel]:
        """Return the models the user turned on, by the name they see."""
        return list(
            self.session.scalars(
                select(AddedLlmModel)
                .where(AddedLlmModel.user_id == user_id)
                .order_by(AddedLlmModel.label, AddedLlmModel.provider, AddedLlmModel.model)
            )
        )

    def save(self, user_id: int, provider: str, model: str, label: str) -> None:
        """Insert the model, or only replace its label if the user already has it."""
        self.session.execute(
            insert(AddedLlmModel)
            .values(user_id=user_id, provider=provider, model=model, label=label)
            .on_conflict_do_update(
                index_elements=["user_id", "provider", "model"], set_={"label": label}
            )
        )

    def remove(self, user_id: int, provider: str, model: str) -> None:
        """Delete the model from the user's list, if it is there."""
        self.session.execute(
            delete(AddedLlmModel).where(
                AddedLlmModel.user_id == user_id,
                AddedLlmModel.provider == provider,
                AddedLlmModel.model == model,
            )
        )


class HiddenLlmModelDAO(BaseDAO[HiddenLlmModel]):
    model = HiddenLlmModel

    def list_for_user(self, user_id: int) -> set[tuple[str, str]]:
        """Return the provider and the name of each model the user turned off."""
        rows = self.session.execute(
            select(HiddenLlmModel.provider, HiddenLlmModel.model).where(
                HiddenLlmModel.user_id == user_id
            )
        )
        return {(provider, model) for provider, model in rows}

    def save(self, user_id: int, provider: str, model: str) -> None:
        """Insert the model, unless the user already turned it off."""
        self.session.execute(
            insert(HiddenLlmModel)
            .values(user_id=user_id, provider=provider, model=model)
            .on_conflict_do_nothing()
        )

    def remove(self, user_id: int, provider: str, model: str) -> None:
        """Delete the model from those the user turned off, if it is there."""
        self.session.execute(
            delete(HiddenLlmModel).where(
                HiddenLlmModel.user_id == user_id,
                HiddenLlmModel.provider == provider,
                HiddenLlmModel.model == model,
            )
        )
