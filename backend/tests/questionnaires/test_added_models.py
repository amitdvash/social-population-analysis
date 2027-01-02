"""Models that users turn on for themselves, from the API to a run (#261)."""

import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue
from sqlalchemy.orm import Session

from src.accounts import service as accounts_service
from src.accounts.models import User
from src.clients.llm.exceptions import (
    LLMKeyMissingError,
    LLMQuotaUsedUpError,
    LLMRequestError,
    LLMUnavailableError,
)
from src.clients.llm.registry import PROVIDERS
from src.config import LLMModel, settings
from src.datasets.models import Dataset
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.jobs.types import LLMChoice
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.questionnaires import service
from src.shared.result_store import read_run_metadata
from tests.auth_helpers import OWNER_EMAIL, log_in, make_user
from tests.projects.helpers import add_to_project
from tests.questionnaires.helpers import (
    PARAMS,
    FakeProvider,
    as_class,
    list_as,
    outside_provider,
    reply,
)
from tests.questionnaires.test_resume import (
    QUOTA_USED_UP,
    metadata_of,
    refuse_after,
    save_key,
    work,
    worker_sessions,
)

__all__ = ["worker_sessions"]

ADDED = "maker/model:v1"
ON_ADDED = LLMChoice(provider="first", model=ADDED)
MODELS = "/api/questionnaires/models"
PROVIDER_MODELS = "/api/llm-models"
MEMBER_EMAIL = "member@lab.example"
QUOTA_AT = datetime(2027, 1, 1, tzinfo=UTC)


@pytest.fixture(autouse=True)
def first(monkeypatch: pytest.MonkeyPatch, worker_sessions: None) -> FakeProvider:
    """An allowed provider with one model on for everyone and two more in its list."""
    fake = outside_provider("First", "shared")
    list_as(fake, "shared", ADDED, "maker/other")
    monkeypatch.setitem(PROVIDERS, "first", as_class(fake))
    monkeypatch.setattr(settings, "llm_providers", ["first"])
    return fake


@pytest.fixture
def asker(db_session: Session, access: ProjectAccess, client: TestClient) -> User:
    """The project's owner, logged in, with a key."""
    save_key(db_session, access.user, "first")
    log_in(client, OWNER_EMAIL)
    return access.user


@pytest.fixture
def member(db_session: Session, project: Project) -> User:
    member = make_user(db_session, email=MEMBER_EMAIL)
    add_to_project(db_session, project, member)
    save_key(db_session, member, "first")
    return member


@pytest.fixture
def run(db_session: Session, access: ProjectAccess, asker: User, dataset: Dataset) -> Job:
    """A queued run of the owner on a model they added."""
    accounts_service.turn_on_llm_model(db_session, asker, "first", ADDED)
    params = PARAMS.model_copy(update={"dataset_id": dataset.id, **ON_ADDED.model_dump()})
    return service.start_run(db_session, access, params)


def add(client: TestClient, model: str = ADDED, provider: str = "first") -> tuple[int, str | None]:
    response = client.post(PROVIDER_MODELS, json={"provider": provider, "model": model})
    return response.status_code, response.json()["code"] if response.content else None


def offered(client: TestClient) -> list[str]:
    return [item["model"] for item in client.get(MODELS).json()]


def states(client: TestClient, provider: str = "first") -> list[tuple[str, str, str]]:
    """Return each listed model, whether it is one of the defaults, and whether it is on."""
    listed = client.get(f"{PROVIDER_MODELS}/{provider}").json()["models"]
    return [
        (
            item["model"],
            "default" if item["is_default"] else "other",
            "on" if item["is_on"] else "off",
        )
        for item in listed
    ]


def turn_off(client: TestClient, model: str, provider: str = "first") -> int:
    return client.delete(PROVIDER_MODELS, params={"provider": provider, "model": model}).status_code


def model_id_of_run(job: Job) -> JsonValue:
    metadata = read_run_metadata(jobs_service.run_directory(job.id))
    assert metadata is not None
    return service.saved_provenance(metadata)["model_id"]


def run_url(project: Project, job: Job, page: str) -> str:
    return f"/api/projects/{project.id}/jobs/{job.id}/{page}"


def test_a_user_adds_a_model_runs_it_and_opens_its_results(
    client: TestClient,
    db_session: Session,
    project: Project,
    asker: User,
    dataset: Dataset,
    first: FakeProvider,
) -> None:
    assert add(client) == (204, None)
    assert offered(client) == ["shared", ADDED]

    body = PARAMS.model_dump() | {"dataset_id": dataset.id} | ON_ADDED.model_dump()
    started = client.post(f"/api/projects/{project.id}/questionnaire-runs", json=body)
    job = db_session.get_one(Job, started.json()["id"])
    work(db_session, job)

    assert job.status == JobStatus.SUCCEEDED
    assert {call["model"] for call in first.calls} == {ADDED}
    # The provider then stops offering it, and the user takes it off the list.
    list_as(first, "shared")
    assert client.delete(PROVIDER_MODELS, params=ON_ADDED.model_dump()).status_code == 204
    assert offered(client) == ["shared"]
    summary = client.get(f"/api/projects/{project.id}/questionnaire-runs/{job.id}/summary").json()
    assert summary["params"]["model_label"] == f"Label of {ADDED}"
    assert summary["provenance"]["model_id"] == f"first/{ADDED}"
    assert summary["authors_by_outcome"]["scored"] == 2


def test_one_users_list_does_not_change_anothers(
    client: TestClient, asker: User, member: User, dataset: Dataset, project: Project
) -> None:
    add(client)
    body = PARAMS.model_dump() | {"dataset_id": dataset.id} | ON_ADDED.model_dump()

    log_in(client, MEMBER_EMAIL)
    refused = client.post(f"/api/projects/{project.id}/questionnaire-runs", json=body)

    assert offered(client) == ["shared"]
    assert (refused.status_code, refused.json()["code"]) == (422, "llm_model_not_allowed")

    # The member adds and removes the same model, and the owner keeps it.
    add(client)
    client.delete(PROVIDER_MODELS, params=ON_ADDED.model_dump())
    log_in(client, OWNER_EMAIL)
    assert offered(client) == ["shared", ADDED]


def test_only_an_allowed_providers_own_model_can_be_added(
    client: TestClient, asker: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    second = outside_provider("Second", "other")
    list_as(second, ADDED)
    monkeypatch.setitem(PROVIDERS, "second", as_class(second))

    assert add(client, "maker/unknown") == (422, "llm_model_not_offered")
    assert add(client, provider="second") == (404, "unknown_llm_provider")
    # Local models are only the ones the installation set.
    assert add(client, provider="ollama") == (404, "unknown_llm_provider")
    assert add(client, provider="missing") == (404, "unknown_llm_provider")
    assert add(client, "x" * 201)[0] == 422
    assert offered(client) == ["shared"]


def test_adding_needs_a_login(client: TestClient) -> None:
    assert client.get(f"{PROVIDER_MODELS}/first").status_code == 401
    assert add(client)[0] == 401
    assert client.delete(PROVIDER_MODELS, params=ON_ADDED.model_dump()).status_code == 401


def test_a_model_too_small_for_the_longest_prompt_is_neither_listed_nor_added(
    client: TestClient, asker: User, first: FakeProvider
) -> None:
    list_as(first, ADDED, context_tokens=6_000)

    assert states(client) == [("shared", "default", "on")]
    assert add(client) == (422, "llm_model_not_offered")


def test_adding_again_and_removing_what_is_not_there_change_nothing(
    client: TestClient, asker: User
) -> None:
    assert [add(client), add(client)] == [(204, None)] * 2
    assert (
        client.delete(PROVIDER_MODELS, params={"provider": "first", "model": "x"}).status_code
        == 204
    )
    # One that is on for everyone stays once.
    assert add(client, "shared") == (204, None)
    assert offered(client) == ["shared", ADDED]


def test_the_models_of_a_provider_that_is_no_longer_allowed_are_hidden(
    client: TestClient, asker: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(client)
    monkeypatch.setattr(settings, "llm_providers", [])

    assert client.get(f"{PROVIDER_MODELS}/first").status_code == 404
    assert ADDED not in offered(client)


def test_a_providers_models_come_in_three_groups_with_its_prices(
    client: TestClient, asker: User
) -> None:
    add(client)

    body = client.get(f"{PROVIDER_MODELS}/first").json()

    assert states(client) == [
        ("shared", "default", "on"),
        (ADDED, "other", "on"),
        ("maker/other", "other", "off"),
    ]
    assert (body["unavailable_code"], body["unavailable_reason"]) == (None, None)
    assert body["models"][1] == {
        "model": ADDED,
        "label": f"Label of {ADDED}",
        "price": "paid",
        "is_tested": False,
        "is_default": False,
        "is_on": True,
        "input_price": 0.1,
        "output_price": 0.4,
        "context_tokens": 100_000,
    }


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (LLMUnavailableError("First could not be reached."), "not_ready"),
        (LLMKeyMissingError("First"), "missing_key"),
    ],
)
def test_without_the_providers_list_a_user_still_sees_and_turns_off_their_models(
    client: TestClient,
    asker: User,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    code: str,
) -> None:
    def fail(api_key: object) -> None:
        raise error

    add(client)
    monkeypatch.setattr(first, "list_models", fail)

    body = client.get(f"{PROVIDER_MODELS}/first").json()

    assert (body["unavailable_code"], body["unavailable_reason"]) == (code, str(error))
    assert states(client) == [("shared", "default", "on"), (ADDED, "other", "on")]
    assert {item["input_price"] for item in body["models"]} == {None}
    # The run form does not wait for the list.
    assert offered(client) == ["shared", ADDED]
    assert client.delete(PROVIDER_MODELS, params=ON_ADDED.model_dump()).status_code == 204
    assert offered(client) == ["shared"]


def test_a_user_turns_off_a_default_model_for_themselves_and_on_again(
    client: TestClient, asker: User, member: User, first: FakeProvider, dataset: Dataset
) -> None:
    assert [turn_off(client, "shared"), turn_off(client, "shared")] == [204, 204]

    assert states(client)[0] == ("shared", "default", "off")
    assert offered(client) == []
    body = PARAMS.model_dump() | {"dataset_id": dataset.id, "provider": "first", "model": "shared"}
    refused = client.post(f"/api/projects/{dataset.project_id}/questionnaire-runs", json=body)
    assert (refused.status_code, refused.json()["code"]) == (422, "llm_model_not_allowed")
    log_in(client, MEMBER_EMAIL)
    assert offered(client) == ["shared"]

    log_in(client, OWNER_EMAIL)
    # Also when the provider does not list it now.
    list_as(first, "maker/other")
    assert add(client, "shared") == (204, None)
    assert offered(client) == ["shared"]


def test_a_model_that_became_a_default_can_be_turned_off_and_stays_off_when_it_leaves(
    client: TestClient, asker: User, first: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(client)
    [shared] = first.recommended_models
    default_since = (shared, replace(shared, model=ADDED, model_id="added"))
    monkeypatch.setattr(type(first), "recommended_models", default_since)
    assert states(client)[1] == (ADDED, "default", "on")

    assert turn_off(client, ADDED) == 204

    assert offered(client) == ["shared"]
    monkeypatch.setattr(type(first), "recommended_models", (shared,))
    assert offered(client) == ["shared"]
    assert add(client) == (204, None)
    assert offered(client) == ["shared", ADDED]


def test_a_local_model_can_be_turned_off_and_its_run_still_resumes(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    asker: User,
    dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local = FakeProvider()
    monkeypatch.setitem(PROVIDERS, "ollama", as_class(local))
    model = LLMModel(provider="ollama", model="quartz:8b", label="Quartz")
    monkeypatch.setattr(settings, "llm_models", [model])
    params = PARAMS.model_copy(
        update={"dataset_id": dataset.id, "provider": "ollama", "model": "quartz:8b"}
    )
    job = service.start_run(db_session, access, params)
    refuse_after(local, 1, LLMUnavailableError("Down."))
    work(db_session, job)
    local.respond = reply
    providers = client.get(PROVIDER_MODELS).json()
    assert [(item["provider"], item["sends_posts_out"]) for item in providers] == [
        ("ollama", False),
        ("first", True),
    ]
    assert states(client, "ollama") == [("quartz:8b", "default", "on")]

    assert turn_off(client, "quartz:8b", "ollama") == 204

    assert states(client, "ollama") == [("quartz:8b", "default", "off")]
    assert offered(client) == ["shared"]
    [option] = jobs_service.list_resume_options(db_session, access, job.id)
    assert (option.label, option.price, option.is_current) == ("Quartz", "free", True)
    runner.resume(db_session, access, job.id)
    work(db_session, job)
    assert job.status == JobStatus.SUCCEEDED


def test_a_run_on_a_default_model_resumes_after_its_user_turned_it_off(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    asker: User,
    dataset: Dataset,
    first: FakeProvider,
) -> None:
    params = PARAMS.model_copy(
        update={"dataset_id": dataset.id, "provider": "first", "model": "shared"}
    )
    job = service.start_run(db_session, access, params)
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, job)
    first.respond = reply

    assert turn_off(client, "shared") == 204
    runner.resume(db_session, access, job.id)
    work(db_session, job)

    assert job.status == JobStatus.SUCCEEDED


def test_the_usage_covers_the_models_the_user_added(
    db_session: Session, asker: User, first: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[list[str]] = []
    real_usage = first.usage
    monkeypatch.setattr(
        first, "usage", lambda key, models: asked.append(models) or real_usage(key, models)
    )
    accounts_service.turn_on_llm_model(db_session, asker, "first", ADDED)

    usage = accounts_service.get_llm_usage(db_session, asker, "first")

    assert asked == [["shared", ADDED]]
    assert [model.label for model in usage.models] == ["Shared", f"Label of {ADDED}"]


def test_a_run_whose_model_the_provider_removed_fails_with_a_clear_message(
    db_session: Session, run: Job, first: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    refuse_after(first, 1, LLMRequestError("First does not offer this model any more."))

    work(db_session, run)

    assert (run.status, run.error_message) == (
        JobStatus.FAILED,
        "First does not offer this model any more.",
    )
    assert run.progress_done == 1


def test_anyone_in_the_project_resumes_a_run_on_a_model_only_its_starter_added(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    asker: User,
    member: User,
    run: Job,
    first: FakeProvider,
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    accounts_service.turn_off_llm_model(db_session, asker, "first", ADDED)
    first.respond = reply
    log_in(client, MEMBER_EMAIL)

    [option] = client.get(run_url(project, run, "resume-options")).json()
    resumed = client.post(run_url(project, run, "resume"))
    work(db_session, run)

    assert (option["model"], option["label"], option["is_current"]) == (
        ADDED,
        f"Label of {ADDED}",
        True,
    )
    assert resumed.status_code == 200
    assert run.status == JobStatus.SUCCEEDED
    assert first.api_keys[-1] == f"key-of-user-{member.id}-at-first"
    # Resuming it did not put it on their list.
    assert offered(client) == ["shared"]


@pytest.mark.parametrize("model", ["shared", ADDED])
def test_a_run_resumes_after_its_model_joined_or_left_the_ones_on_for_everyone(
    db_session: Session,
    access: ProjectAccess,
    asker: User,
    dataset: Dataset,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
    model: str,
) -> None:
    accounts_service.turn_on_llm_model(db_session, asker, "first", ADDED)
    params = PARAMS.model_copy(
        update={"dataset_id": dataset.id, "provider": "first", "model": model}
    )
    job = service.start_run(db_session, access, params)
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, job)
    saved = model_id_of_run(job)
    first.respond = reply
    [recommended] = first.recommended_models
    now_on = replace(recommended, model=ADDED, model_id="new-id")
    monkeypatch.setattr(type(first), "recommended_models", (now_on,))

    options = jobs_service.list_resume_options(db_session, access, job.id)
    runner.resume(db_session, access, job.id)
    work(db_session, job)

    assert [(option.model, option.is_current) for option in options] == [(model, True)]
    assert job.status == JobStatus.SUCCEEDED
    # Its results stay comparable with what it was when it started.
    assert model_id_of_run(job) == saved


def test_a_run_on_a_provider_that_is_no_longer_allowed_cannot_be_resumed(
    client: TestClient,
    db_session: Session,
    project: Project,
    run: Job,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    second = outside_provider("Second", "other", "other-model")
    monkeypatch.setitem(PROVIDERS, "second", as_class(second))
    monkeypatch.setattr(settings, "llm_providers", ["second"])

    assert client.get(run_url(project, run, "resume-options")).json() == []
    assert client.post(run_url(project, run, "resume")).status_code == 409


def test_a_resume_sends_the_options_the_run_started_with(
    db_session: Session,
    access: ProjectAccess,
    run: Job,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    saved = metadata_of(run)
    first.respond = reply
    monkeypatch.setattr(first, "request_options", lambda model, reasoning: {"temperature": 1})

    runner.resume(db_session, access, run.id)
    work(db_session, run)

    assert run.status == JobStatus.SUCCEEDED
    stored = json.loads(saved)["config"]["provenance"]["llm_options"]
    assert first.options_sent
    assert all(sent == stored for sent in first.options_sent)
    assert metadata_of(run) == saved


def test_a_run_that_first_saved_at_another_provider_stores_the_options_it_sent_there(
    db_session: Session,
    access: ProjectAccess,
    asker: User,
    dataset: Dataset,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    second = outside_provider("Second", "vendor/shared")
    monkeypatch.setitem(PROVIDERS, "second", as_class(second))
    monkeypatch.setattr(settings, "llm_providers", ["first", "second"])
    save_key(db_session, asker, "second")
    on_first = LLMChoice(provider="first", model="shared")
    on_second = LLMChoice(provider="second", model="vendor/shared")
    params = PARAMS.model_copy(update={"dataset_id": dataset.id, **on_first.model_dump()})
    job = service.start_run(db_session, access, params)
    accounts_service.remove_llm_key(db_session, asker, "first", None)
    work(db_session, job)
    refuse_after(second, 1, QUOTA_USED_UP)

    runner.resume(db_session, access, job.id, on_second)
    work(db_session, job)
    save_key(db_session, asker, "first")
    runner.resume(db_session, access, job.id, on_first)
    work(db_session, job)

    assert job.status == JobStatus.SUCCEEDED
    provenance = json.loads(metadata_of(job))["config"]["provenance"]
    assert provenance["llm"] == on_second.model_dump()
    assert provenance["llm_options"] == second.options_sent[0] == second.options
    # Not the saved ones, which another provider would refuse.
    assert first.options_sent == [first.options]


def test_a_model_known_at_two_providers_goes_on_at_the_other_one(
    db_session: Session,
    access: ProjectAccess,
    asker: User,
    dataset: Dataset,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The free variant of a recommended model is the same model.
    monkeypatch.setattr(type(first), "weights_of", lambda model: model.removesuffix(":free"))
    list_as(first, "shared:free", ADDED)
    for model in ("shared:free", ADDED):
        accounts_service.turn_on_llm_model(db_session, asker, "first", model)
    params = PARAMS.model_copy(
        update={"dataset_id": dataset.id, "provider": "first", "model": "shared:free"}
    )
    job = service.start_run(db_session, access, params)
    refuse_after(first, 1, LLMQuotaUsedUpError("First", QUOTA_AT))
    work(db_session, job)

    options = jobs_service.list_resume_options(db_session, access, job.id)

    assert [(option.model, option.is_current) for option in options] == [
        ("shared", False),
        ("shared:free", True),
    ]
