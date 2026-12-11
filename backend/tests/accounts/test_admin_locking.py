"""Concurrency test on two real connections, with committed data.

``db_session`` cannot be used here: its rows are never committed, so a second connection
would not see them. The test commits its own rows and deletes them at the end.
"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from src.accounts import service
from src.accounts.constants import Role
from src.accounts.dao import UserDAO
from src.accounts.exceptions import LastActiveAdminError
from src.accounts.models import User
from tests.auth_helpers import make_user
from tests.db import LOCK_WAIT_TIMEOUT_SECONDS, wait_until_a_connection_waits_for_a_lock


@pytest.fixture
def two_admins(migrated_engine: Engine, fast_password_hashing: None) -> Iterator[list[User]]:
    """The only two active admins, committed; deleted after the test."""
    with Session(migrated_engine, expire_on_commit=False) as session:
        admins = [
            make_user(session, email=f"lock-admin-{number}@lab.example", role=Role.ADMIN)
            for number in range(2)
        ]
        session.commit()
    try:
        yield admins
    finally:
        with Session(migrated_engine) as session:
            session.execute(delete(User).where(User.id.in_([admin.id for admin in admins])))
            session.commit()


def step_down_in_own_session(engine: Engine, admin_id: int) -> None:
    with Session(engine) as session:
        admin = session.get_one(User, admin_id)
        service.update_user(
            session,
            admin,
            admin_id,
            email=None,
            full_name=None,
            role=Role.USER,
            is_active=None,
            client_ip=None,
        )


def test_two_admins_stepping_down_at_once_leave_one_active_admin(
    migrated_engine: Engine, two_admins: list[User]
) -> None:
    first, second = two_admins
    # The executor is exited last, so a failure closes the first session, releasing the
    # locks, before waiting for the second request's thread.
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        Session(migrated_engine, expire_on_commit=False) as first_request,
    ):
        # The first request holds the admin locks, as if it had just counted the admins.
        UserDAO(first_request).lock_active_admin_ids()
        second_request = executor.submit(step_down_in_own_session, migrated_engine, second.id)
        wait_until_a_connection_waits_for_a_lock(migrated_engine)

        service.update_user(
            first_request,
            first,
            first.id,
            email=None,
            full_name=None,
            role=Role.USER,
            is_active=None,
            client_ip=None,
        )

        with pytest.raises(LastActiveAdminError):
            second_request.result(timeout=LOCK_WAIT_TIMEOUT_SECONDS)

    with Session(migrated_engine) as session:
        active_admins = session.scalars(
            select(User.id).where(User.role == Role.ADMIN, User.is_active)
        ).all()
    assert active_admins == [second.id]
