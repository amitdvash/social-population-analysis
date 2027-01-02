import logging
from collections.abc import Mapping
from typing import override

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue, SecretStr
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from src.accounts import service
from src.accounts.constants import LLM_KEY_MAX_LENGTH, Role
from src.accounts.exceptions import (
    LlmKeyNotNeededError,
    UnknownLlmProviderError,
    UnreadableLlmKeyError,
)
from src.accounts.models import LlmApiKey, User
from src.clients.llm.base import LLMProvider
from src.clients.llm.registry import PROVIDERS
from src.clients.llm.types import LLMReply
from src.clients.postgres import Base
from src.config import settings
from src.db_models import import_all_models
from tests.auth_helpers import log_in, make_user

KEY = "sk-alpha-0123456789abcdef-3f9a"
OTHER_KEY = "sk-other-fedcba9876543210-77b2"


class AlphaProvider(LLMProvider):
    label = "Alpha"
    needs_api_key = True
    sends_posts_out = True
    options = {}

    @override
    def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        options: Mapping[str, JsonValue],
        api_key: SecretStr | None = None,
    ) -> LLMReply:
        raise NotImplementedError

    @override
    def unavailable_reason(self, model: str) -> str | None:
        raise NotImplementedError

    @override
    def model_revision(self, model: str) -> str:
        raise NotImplementedError


class BetaProvider(AlphaProvider):
    label = "Beta"


@pytest.fixture(autouse=True)
def providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(PROVIDERS, "alpha", AlphaProvider)
    monkeypatch.setitem(PROVIDERS, "beta", BetaProvider)
    monkeypatch.setattr(settings, "llm_providers", ["alpha", "beta"])


@pytest.fixture
def user(db_session: Session, client: TestClient) -> User:
    """The user the client is logged in as."""
    user = make_user(db_session)
    log_in(client)
    return user


def save(client: TestClient, provider: str = "alpha", key: str = KEY) -> None:
    response = client.put(f"/api/llm-keys/{provider}", json={"api_key": key})
    assert response.status_code == 200, response.text


def masked_keys(client: TestClient) -> dict[str, str | None]:
    return {row["provider"]: row["masked_key"] for row in client.get("/api/llm-keys").json()}


def saved_key(session: Session, user: User, provider: str = "alpha") -> str | None:
    key = service.get_llm_key(session, user.id, provider)
    return key.get_secret_value() if key else None


def test_the_list_has_every_provider_that_needs_a_key_and_not_ollama(
    client: TestClient, user: User
) -> None:
    assert client.get("/api/llm-keys").json() == [
        {"provider": "alpha", "label": "Alpha", "masked_key": None},
        {"provider": "beta", "label": "Beta", "masked_key": None},
    ]


def test_a_provider_the_installation_does_not_allow_is_not_there(
    client: TestClient, db_session: Session, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    save(client)
    monkeypatch.setattr(settings, "llm_providers", ["beta"])

    assert masked_keys(client) == {"beta": None}
    response = client.put("/api/llm-keys/alpha", json={"api_key": KEY})
    assert (response.status_code, response.json()["code"]) == (404, "unknown_llm_provider")
    with pytest.raises(UnknownLlmProviderError):
        service.get_llm_key(db_session, user.id, "alpha")


def test_keys_are_saved_replaced_and_removed_for_each_provider_separately(
    client: TestClient, db_session: Session, user: User
) -> None:
    response = client.put("/api/llm-keys/alpha", json={"api_key": f"  {KEY}\n"})
    assert response.json() == {"provider": "alpha", "label": "Alpha", "masked_key": "••••3f9a"}
    assert masked_keys(client) == {"alpha": "••••3f9a", "beta": None}
    save(client, "beta", OTHER_KEY)
    assert saved_key(db_session, user, "alpha") == KEY
    assert saved_key(db_session, user, "beta") == OTHER_KEY

    save(client, "alpha", "sk-alpha-a-second-key-0001")
    assert masked_keys(client) == {"alpha": "••••0001", "beta": "••••77b2"}
    assert saved_key(db_session, user, "alpha") == "sk-alpha-a-second-key-0001"

    assert client.delete("/api/llm-keys/alpha").status_code == 204
    assert masked_keys(client) == {"alpha": None, "beta": "••••77b2"}
    assert saved_key(db_session, user, "alpha") is None
    assert saved_key(db_session, user, "beta") == OTHER_KEY
    # Removing a key that is not there is not an error.
    assert client.delete("/api/llm-keys/alpha").status_code == 204


def test_the_mask_of_a_short_key_shows_none_of_it(client: TestClient, user: User) -> None:
    save(client, key="abcdefghijklmno")
    assert masked_keys(client)["alpha"] == "••••"

    save(client, key="abcdefghijklmnop")
    assert masked_keys(client)["alpha"] == "••••mnop"


def test_a_user_cannot_read_or_change_another_users_key(
    client: TestClient, db_session: Session, user: User
) -> None:
    save(client)
    other = make_user(db_session, email="other@lab.example")
    log_in(client, "other@lab.example")

    assert masked_keys(client) == {"alpha": None, "beta": None}
    assert saved_key(db_session, other) is None
    client.delete("/api/llm-keys/alpha")
    save(client, key=OTHER_KEY)

    assert saved_key(db_session, user) == KEY
    assert saved_key(db_session, other) == OTHER_KEY


def test_an_admin_sees_no_key_of_another_user_even_masked(
    client: TestClient, db_session: Session, user: User
) -> None:
    save(client)
    make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    log_in(client, "admin@lab.example")

    assert masked_keys(client) == {"alpha": None, "beta": None}
    users = client.get("/api/admin/users")
    assert users.status_code == 200
    assert "3f9a" not in users.text
    assert "key" not in users.text


def test_the_endpoints_need_a_login_with_a_permanent_password(
    client: TestClient, db_session: Session
) -> None:
    assert client.get("/api/llm-keys").status_code == 401
    assert client.put("/api/llm-keys/alpha", json={"api_key": KEY}).status_code == 401
    assert client.delete("/api/llm-keys/alpha").status_code == 401

    make_user(db_session, must_change_password=True)
    log_in(client)
    assert client.get("/api/llm-keys").status_code == 403


@pytest.mark.parametrize(
    ("provider", "status", "code"),
    [("nowhere", 404, "unknown_llm_provider"), ("ollama", 400, "llm_key_not_needed")],
)
def test_a_provider_that_takes_no_key_is_refused(
    client: TestClient, db_session: Session, user: User, provider: str, status: int, code: str
) -> None:
    for response in (
        client.put(f"/api/llm-keys/{provider}", json={"api_key": KEY}),
        client.delete(f"/api/llm-keys/{provider}"),
    ):
        assert (response.status_code, response.json()["code"]) == (status, code)
    with pytest.raises((UnknownLlmProviderError, LlmKeyNotNeededError)):
        service.get_llm_key(db_session, user.id, provider)
    assert db_session.scalars(select(LlmApiKey)).all() == []


@pytest.mark.parametrize(
    "key",
    ["", " \n ", "sk-alpha with-spaces", "sk-alpha-מפתח", "sk-alpha\x00nul", "k" * 513],
    ids=["empty", "only spaces", "inner space", "not ascii", "control character", "too long"],
)
def test_an_invalid_key_is_refused_without_echoing_it_and_the_saved_one_stays(
    client: TestClient, db_session: Session, user: User, key: str
) -> None:
    save(client)

    response = client.put("/api/llm-keys/alpha", json={"api_key": key})

    assert (response.status_code, response.json()["code"]) == (400, "invalid_llm_key")
    if key.strip():
        assert key not in response.text
    assert saved_key(db_session, user) == KEY


def test_the_longest_allowed_key_is_saved(
    client: TestClient, db_session: Session, user: User
) -> None:
    save(client, key="k" * LLM_KEY_MAX_LENGTH)

    assert saved_key(db_session, user) == "k" * LLM_KEY_MAX_LENGTH


def test_the_key_is_in_no_log_record_and_no_error_response(
    client: TestClient, db_session: Session, user: User, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    save(client)
    client.get("/api/llm-keys")
    assert "LLM key for alpha saved" in caplog.text
    errors = [
        client.put("/api/llm-keys/nowhere", json={"api_key": KEY}),
        client.put("/api/llm-keys/ollama", json={"api_key": KEY}),
        client.put("/api/llm-keys/alpha", json={"api_key": f"{KEY} {KEY}"}),
        # Bodies that fail before the service: a wrong type, a wrong field, broken JSON.
        client.put("/api/llm-keys/alpha", json={"api_key": [KEY]}),
        client.put("/api/llm-keys/alpha", json={"key": KEY}),
        client.put("/api/llm-keys/alpha", json=KEY),
        client.put("/api/llm-keys/alpha", content=f'{{"api_key": "{KEY}'),
    ]
    db_session.execute(update(LlmApiKey).values(encrypted_key=b"damaged" * 10))
    with pytest.raises(UnreadableLlmKeyError) as unreadable:
        service.get_llm_key(db_session, user.id, "alpha")
    client.delete("/api/llm-keys/alpha")

    for response in errors:
        assert response.status_code >= 400
        assert KEY not in response.text
    assert KEY not in str(unreadable.value)
    for record in caplog.records:
        assert KEY not in record.getMessage()
        assert KEY not in repr(record.__dict__)


def test_the_database_holds_the_key_only_encrypted(
    client: TestClient, db_session: Session, user: User
) -> None:
    save(client)

    encrypted = db_session.scalar(select(LlmApiKey.encrypted_key))
    assert encrypted is not None
    assert KEY.encode() not in encrypted
    import_all_models()
    for table in Base.metadata.sorted_tables:
        for row in db_session.execute(text(f'SELECT t::text FROM "{table.name}" AS t')).scalars():
            assert KEY not in row
            assert KEY.encode().hex() not in row
    # A new nonce each time, so equal keys do not look equal.
    save(client)
    db_session.expire_all()
    assert db_session.scalar(select(LlmApiKey.encrypted_key)) != encrypted


def test_a_key_read_for_a_run_is_hidden_when_printed(
    client: TestClient, db_session: Session, user: User
) -> None:
    save(client)

    key = service.get_llm_key(db_session, user.id, "alpha")

    assert key is not None
    assert KEY not in f"{key} {key!r}"


@pytest.mark.parametrize("copied_to", ["another user", "another provider"])
def test_a_row_copied_to_another_user_or_provider_does_not_decrypt(
    client: TestClient, db_session: Session, user: User, copied_to: str
) -> None:
    save(client)
    row = db_session.scalars(select(LlmApiKey)).one()
    other = make_user(db_session, email="other@lab.example")
    user_id, provider = (other.id, "alpha") if copied_to == "another user" else (user.id, "beta")
    db_session.add(
        LlmApiKey(
            user_id=user_id,
            provider=provider,
            encrypted_key=row.encrypted_key,
            last_characters=row.last_characters,
        )
    )
    db_session.flush()

    with pytest.raises(UnreadableLlmKeyError):
        service.get_llm_key(db_session, user_id, provider)


def test_after_the_secret_changes_a_key_is_unreadable_until_it_is_entered_again(
    client: TestClient, db_session: Session, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    save(client)
    monkeypatch.setattr(settings, "api_keys_secret", SecretStr("another secret" * 4))

    with pytest.raises(UnreadableLlmKeyError, match="Your saved Alpha API key .* Enter it again"):
        service.get_llm_key(db_session, user.id, "alpha")
    assert client.get("/api/llm-keys").status_code == 200

    save(client)
    assert saved_key(db_session, user) == KEY
