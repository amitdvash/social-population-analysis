from contextlib import nullcontext

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.accounts import cli, security
from src.accounts.constants import Role
from src.accounts.dao import UserDAO
from src.accounts.models import User
from tests.auth_helpers import make_user

# These tests hash passwords but do not use the app fixture, which turns fast hashing on.
pytestmark = pytest.mark.usefixtures("fast_password_hashing")

ADMIN_PASSWORD = "an admin passphrase"
CREATE_ADMIN = ["create-admin", "--email", " Admin@Lab.Example ", "--full-name", "Lab Admin"]


@pytest.fixture(autouse=True)
def cli_session(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "SessionLocal", lambda: nullcontext(db_session))


def answer_prompts(monkeypatch: pytest.MonkeyPatch, *answers: str) -> list[str]:
    """Answer getpass prompts in order, and return the prompts that were shown."""
    prompts: list[str] = []
    remaining = iter(answers)

    def fake_getpass(prompt: str) -> str:
        prompts.append(prompt)
        return next(remaining)

    monkeypatch.setattr(cli, "getpass", fake_getpass)
    return prompts


def count_users(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(User)) or 0


def test_create_admin_prompts_for_the_password_and_creates_an_admin(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts = answer_prompts(monkeypatch, ADMIN_PASSWORD, ADMIN_PASSWORD)

    assert cli.main(CREATE_ADMIN) == 0

    admin = UserDAO(db_session).get_by_email("admin@lab.example")
    assert admin is not None
    assert (admin.full_name, admin.role) == ("Lab Admin", "admin")
    assert admin.must_change_password is False
    assert security.verify_password(ADMIN_PASSWORD, admin.password_hash)
    assert prompts == ["Password: ", "Repeat password: "]
    output = capsys.readouterr()
    assert ADMIN_PASSWORD not in output.out + output.err


def test_create_admin_with_an_existing_email_fails_and_changes_nothing(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    existing = make_user(db_session, email="admin@lab.example")
    answer_prompts(monkeypatch, ADMIN_PASSWORD, ADMIN_PASSWORD)

    assert cli.main(CREATE_ADMIN) == 1

    assert count_users(db_session) == 1
    assert existing.role == "user"
    assert "already exists" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("email", "full_name"),
    [("not-an-email", "Lab Admin"), ("admin@lab.example", "   "), ("admin@lab.example", "x" * 101)],
    ids=["invalid email", "blank name", "name too long"],
)
def test_create_admin_with_an_invalid_field_creates_nothing(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    email: str,
    full_name: str,
) -> None:
    answer_prompts(monkeypatch, ADMIN_PASSWORD, ADMIN_PASSWORD)

    assert cli.main(["create-admin", "--email", email, "--full-name", full_name]) == 1

    assert count_users(db_session) == 0
    assert "Nothing was created." in capsys.readouterr().err


@pytest.mark.parametrize(
    "answers",
    [
        (ADMIN_PASSWORD, "a different passphrase"),
        ("short", "short"),
        ("סיסמה-ארוכה-בעברית", "סיסמה-ארוכה-בעברית"),
    ],
    ids=["passwords differ", "password too short", "password not ASCII"],
)
def test_create_admin_with_a_bad_password_creates_nothing(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, answers: tuple[str, str]
) -> None:
    answer_prompts(monkeypatch, *answers)

    assert cli.main(CREATE_ADMIN) == 1

    assert count_users(db_session) == 0


def test_cli_does_not_accept_the_password_as_an_argument() -> None:
    with pytest.raises(SystemExit):
        cli.main([*CREATE_ADMIN, "--password", "x"])


def test_cli_sets_up_logging_so_admin_creation_is_logged(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[None] = []
    monkeypatch.setattr(cli, "configure_logging", lambda: calls.append(None))
    answer_prompts(monkeypatch, ADMIN_PASSWORD, ADMIN_PASSWORD)

    cli.main(CREATE_ADMIN)

    assert calls == [None]


def test_count_admins_counts_only_active_admins(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    make_user(db_session, email="former@lab.example", role=Role.ADMIN, is_active=False)
    make_user(db_session, email="researcher@lab.example")

    assert cli.main(["count-admins"]) == 0

    assert capsys.readouterr().out == "1\n"
