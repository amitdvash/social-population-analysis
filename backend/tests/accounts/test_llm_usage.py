import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import override

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from src.accounts import service
from src.accounts.constants import Role
from src.accounts.models import User
from src.clients.llm.exceptions import LLMKeyRejectedError, LLMUnavailableError
from src.clients.llm.openai_compatible import OpenAICompatibleProvider
from src.clients.llm.registry import PROVIDERS
from src.clients.llm.types import LLMUsage, ModelPrice, OfferedModel, Quota, QuotaUnit
from src.config import settings
from tests.auth_helpers import log_in, make_user

KEY = "sk-alpha-0123456789abcdef-3f9a"
OTHER_KEY = "sk-other-fedcba9876543210-77b2"
READ_AT = datetime(2026, 12, 28, 12, 5, tzinfo=UTC)
RESETS_AT = datetime(2026, 12, 29, tzinfo=UTC)
# What each key's account has left; a key that is missing here is rejected.
REMAINING = {KEY: 37, OTHER_KEY: 4}


class AlphaProvider(OpenAICompatibleProvider):
    """Registered like any new provider: nothing outside this class knows its numbers."""

    label = "Alpha"
    base_url = "https://alpha.example"
    recommended_models = (
        OfferedModel(model_id="a", model="alpha/a", label="A", price=ModelPrice.FREE),
        OfferedModel(model_id="b", model="alpha/b", label="B", price=ModelPrice.PAID),
    )

    @override
    def usage(self, api_key: SecretStr, models: Sequence[str]) -> LLMUsage:
        remaining = REMAINING.get(api_key.get_secret_value())
        if remaining is None:
            raise LLMKeyRejectedError(self.label)
        quota = Quota(
            models=("alpha/a",),
            unit=QuotaUnit.DAILY_REQUESTS,
            limit=50,
            remaining=remaining,
            resets_at=RESETS_AT,
            read_at=READ_AT,
        )
        return LLMUsage(quotas=(quota,), is_paid=False)


class DownProvider(OpenAICompatibleProvider):
    label = "Down"
    base_url = "https://down.example"

    @override
    def usage(self, api_key: SecretStr, models: Sequence[str]) -> LLMUsage:
        raise LLMUnavailableError("Down could not be reached.")


@pytest.fixture(autouse=True)
def providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(PROVIDERS, "alpha", AlphaProvider)
    monkeypatch.setitem(PROVIDERS, "down", DownProvider)
    monkeypatch.setattr(settings, "llm_providers", ["alpha", "down"])


@pytest.fixture
def user(db_session: Session, client: TestClient) -> User:
    """The user the client is logged in as."""
    user = make_user(db_session)
    log_in(client)
    return user


def save(client: TestClient, key: str = KEY, provider: str = "alpha") -> None:
    response = client.put(f"/api/llm-keys/{provider}", json={"api_key": key})
    assert response.status_code == 200, response.text


def ask(client: TestClient, provider: str = "alpha") -> httpx.Response:
    return client.get(f"/api/llm-keys/{provider}/usage")


def test_the_usage_is_what_the_provider_reports(client: TestClient, user: User) -> None:
    save(client)

    response = ask(client)

    assert response.status_code == 200
    assert response.json() == {
        "models": [{"model": "alpha/a", "label": "A"}, {"model": "alpha/b", "label": "B"}],
        "quotas": [
            {
                "models": ["alpha/a"],
                "unit": "daily_requests",
                "limit": 50,
                "remaining": 37,
                "resets_at": "2026-12-29T00:00:00Z",
                "read_at": "2026-12-28T12:05:00Z",
            }
        ],
        "is_paid": False,
    }


def test_every_user_an_admin_included_gets_only_the_usage_of_their_own_key(
    client: TestClient, db_session: Session, user: User
) -> None:
    save(client)
    make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    log_in(client, "admin@lab.example")

    response = client.get(f"/api/llm-keys/alpha/usage?user_id={user.id}")
    assert (response.status_code, response.json()["code"]) == (409, "llm_key_missing")

    save(client, OTHER_KEY)
    assert ask(client).json()["quotas"][0]["remaining"] == 4


def test_it_needs_a_login_with_a_permanent_password(
    client: TestClient, db_session: Session
) -> None:
    assert ask(client).status_code == 401
    make_user(db_session, must_change_password=True)
    log_in(client)
    assert ask(client).status_code == 403


@pytest.mark.parametrize(
    ("provider", "status", "code"),
    [
        ("nowhere", 404, "unknown_llm_provider"),
        ("ollama", 400, "llm_key_not_needed"),
        # Registered, but this installation does not allow it.
        ("groq", 404, "unknown_llm_provider"),
    ],
)
def test_a_provider_without_a_key_here_is_refused(
    client: TestClient, user: User, provider: str, status: int, code: str
) -> None:
    response = ask(client, provider)

    assert (response.status_code, response.json()["code"]) == (status, code)


def test_a_failure_says_which_one_and_the_key_is_in_no_reply_and_no_log(
    client: TestClient, user: User, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    rejected_key = "sk-revoked-0123456789abcdef"
    save(client, rejected_key)
    save(client, provider="down")

    rejected, down = ask(client), ask(client, "down")
    save(client)
    worked = ask(client)

    assert (rejected.status_code, rejected.json()["code"]) == (409, "llm_key_rejected")
    assert (down.status_code, down.json()["code"]) == (502, "llm_request_failed")
    assert worked.status_code == 200
    for key in (KEY, rejected_key):
        for response in (rejected, down, worked):
            assert key not in response.text
        for record in caplog.records:
            assert key not in record.getMessage()
            assert key not in repr(record.__dict__)


def test_the_database_connection_is_free_while_the_provider_is_asked(
    client: TestClient, db_session: Session, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    save(client)
    in_transaction = []

    def usage(self: AlphaProvider, api_key: SecretStr, models: Sequence[str]) -> LLMUsage:
        in_transaction.append(db_session.in_transaction())
        return LLMUsage()

    monkeypatch.setattr(AlphaProvider, "usage", usage)

    service.get_llm_usage(db_session, user, "alpha")

    assert in_transaction == [False]
