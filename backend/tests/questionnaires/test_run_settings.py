"""The reasoning level and the text per author that a run chooses (#312)."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy.orm import Session

from src.clients.llm.exceptions import LLMUnavailableError
from src.clients.llm.openrouter import OpenRouterProvider
from src.clients.llm.registry import PROVIDERS
from src.clients.llm.types import ModelAbilities, ReasoningLevel
from src.config import settings
from src.datasets.models import Dataset
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.constants import JobStatus
from src.jobs.exceptions import ResumeModelNotAllowedError
from src.jobs.models import Job
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.questionnaires import service
from tests.auth_helpers import OWNER_EMAIL, log_in
from tests.clients.llm.helpers import listed, with_models
from tests.questionnaires.helpers import PARAMS, FakeProvider, reply
from tests.questionnaires.test_resume import (
    ON_FIRST,
    ON_SECOND,
    QUOTA_USED_UP,
    first,
    metadata_of,
    refuse_after,
    save_key,
    second,
    work,
    worker_sessions,
)

__all__ = ["first", "second", "worker_sessions"]

LOW, MEDIUM, HIGH = ReasoningLevel
ROOM_FOR_LONG = 30_000
EVERYTHING = ModelAbilities(
    reasoning={LOW: 4096, MEDIUM: 8192, HIGH: 16_384}, max_prompt_tokens=ROOM_FOR_LONG
)
CHOSEN = {"reasoning": "high", "text_per_author": "long", "posts_per_author": 320}


@pytest.fixture(autouse=True)
def keys(
    db_session: Session, access: ProjectAccess, first: FakeProvider, second: FakeProvider
) -> None:
    for name in ("first", "second"):
        save_key(db_session, access.user, name)


def start(client: TestClient, project: Project, dataset: Dataset, **changes: object) -> Response:
    body = {**PARAMS.model_dump(), "dataset_id": dataset.id, **ON_FIRST.model_dump(), **changes}
    return client.post(f"/api/projects/{project.id}/questionnaire-runs", json=body)


@pytest.fixture
def run(
    client: TestClient,
    db_session: Session,
    project: Project,
    dataset: Dataset,
    first: FakeProvider,
) -> Job:
    """A queued run on the first provider with both choices above the defaults."""
    first.offers = EVERYTHING
    log_in(client, OWNER_EMAIL)
    return db_session.get_one(Job, start(client, project, dataset, **CHOSEN).json()["id"])


def model_of(client: TestClient, provider: str) -> dict[str, object]:
    log_in(client, OWNER_EMAIL)
    models = client.get("/api/questionnaires/models").json()
    return next(model for model in models if model["provider"] == provider)


def test_the_form_is_told_what_each_model_offers(client: TestClient, first: FakeProvider) -> None:
    first.offers = EVERYTHING

    offering, plain = model_of(client, "first"), model_of(client, "second")

    assert offering["reasoning_levels"] == [
        {"level": "low", "max_reply_tokens": 4096},
        {"level": "medium", "max_reply_tokens": 8192},
        {"level": "high", "max_reply_tokens": 16_384},
    ]
    assert offering["text_sizes"] == ["standard", "long"]
    assert (plain["reasoning_levels"], plain["text_sizes"]) == ([], ["standard"])


def test_long_text_is_offered_only_when_hebrew_of_that_length_fits(
    client: TestClient, first: FakeProvider
) -> None:
    first.offers = ModelAbilities(max_prompt_tokens=48_000 // 2)

    assert model_of(client, "first")["text_sizes"] == ["standard"]


def refuse_to_say(provider: FakeProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    def abilities(model: str) -> ModelAbilities:
        raise LLMUnavailableError("First did not report its models.")

    monkeypatch.setattr(provider, "abilities", abilities)


def test_a_provider_that_does_not_say_leaves_a_form_that_can_start_a_run(
    client: TestClient,
    project: Project,
    dataset: Dataset,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refuse_to_say(first, monkeypatch)

    model = model_of(client, "first")
    started = start(client, project, dataset, text_per_author="standard")
    unknown = start(client, project, dataset, reasoning="high")

    assert (model["reasoning_levels"], model["text_sizes"]) == (None, ["standard"])
    assert started.status_code == 201
    assert (unknown.status_code, unknown.json()["code"]) == (502, "llm_request_failed")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"reasoning": "medium"}, "First does not offer medium reasoning for this model."),
        ({"text_per_author": "long"}, "This model does not have room for long text at First."),
    ],
)
def test_a_choice_the_model_does_not_support_is_refused(
    client: TestClient,
    project: Project,
    dataset: Dataset,
    first: FakeProvider,
    changes: dict[str, str],
    message: str,
) -> None:
    first.offers = ModelAbilities(reasoning={LOW: 4096}, max_prompt_tokens=10_000)
    log_in(client, OWNER_EMAIL)

    refused = start(client, project, dataset, **changes)

    assert (refused.status_code, refused.json()["code"]) == (422, "llm_setting_not_supported")
    assert refused.json()["message"].startswith(message)


def test_a_run_saves_and_sends_its_choices(
    db_session: Session, run: Job, first: FakeProvider
) -> None:
    work(db_session, run)

    assert run.status == JobStatus.SUCCEEDED
    config = json.loads(metadata_of(run))["config"]
    assert {key: config["params"][key] for key in CHOSEN} == CHOSEN
    assert config["provenance"]["max_posts_bytes"] == 48_000
    assert first.options_sent == [{**first.options, "effort": "high"}] * 2


def test_a_resume_keeps_the_choices_whatever_the_provider_says_now(
    db_session: Session,
    access: ProjectAccess,
    run: Job,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    first.respond = reply
    refuse_to_say(first, monkeypatch)

    runner.resume(db_session, access, run.id)
    work(db_session, run)

    assert run.status == JobStatus.SUCCEEDED
    assert {sent["effort"] for sent in first.options_sent} == {"high"}


@pytest.mark.parametrize(
    ("offers", "is_offered"),
    [
        (EVERYTHING, True),
        (ModelAbilities(reasoning={LOW: 4096}, max_prompt_tokens=ROOM_FOR_LONG), False),
        (ModelAbilities(reasoning=EVERYTHING.reasoning, max_prompt_tokens=10_000), False),
        (ModelAbilities(), False),
    ],
)
def test_a_resume_offers_only_providers_that_support_the_runs_choices(
    db_session: Session,
    access: ProjectAccess,
    run: Job,
    first: FakeProvider,
    second: FakeProvider,
    offers: ModelAbilities,
    is_offered: bool,
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    second.offers = offers

    options = jobs_service.list_resume_options(db_session, access, run.id)

    assert [item.provider for item in options] == ["first", *["second"] * is_offered]
    if not is_offered:
        with pytest.raises(ResumeModelNotAllowedError):
            runner.resume(db_session, access, run.id, ON_SECOND)
        return
    runner.resume(db_session, access, run.id, ON_SECOND)
    work(db_session, run)
    assert run.status == JobStatus.SUCCEEDED
    assert second.options_sent == [{**second.options, "effort": "high"}]


def test_the_worker_refuses_a_provider_without_the_runs_choices(
    db_session: Session, run: Job, second: FakeProvider
) -> None:
    [attempt] = jobs_service.list_attempts(db_session, run.id)
    attempt.attempt.llm_provider, attempt.attempt.llm_model = ON_SECOND.provider, ON_SECOND.model
    db_session.commit()

    work(db_session, run)

    assert (run.status, run.error_code) == (JobStatus.FAILED, "llm_setting_not_supported")
    assert second.calls == []


def test_a_model_that_left_the_list_after_queueing_stops_the_run_with_that_reason(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = [listed("openai/gpt-oss-20b")]

    class Listing(OpenRouterProvider):
        def __init__(self) -> None:
            super().__init__(with_models(lambda _: httpx.Response(500), models))

    monkeypatch.setitem(PROVIDERS, "openrouter", Listing)
    monkeypatch.setattr(settings, "llm_providers", ["openrouter"])
    save_key(db_session, access.user, "openrouter")
    params = PARAMS.model_copy(
        update={
            "dataset_id": dataset.id,
            "provider": "openrouter",
            "model": "openai/gpt-oss-20b",
            "reasoning": LOW,
        }
    )
    job = service.start_run(db_session, access, params)
    # The worker reads the list for itself.
    monkeypatch.setitem(PROVIDERS, "openrouter", type("Worker", (Listing,), {}))
    models[:] = [listed("maker/other")]

    work(db_session, job)

    assert (job.status, job.error_code) == (JobStatus.FAILED, "llm_request_failed")
    assert "may have stopped offering the model" in (job.error_message or "")


def test_a_run_from_before_the_choices_resumes_at_any_provider_as_it_started(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    first: FakeProvider,
    second: FakeProvider,
) -> None:
    params = PARAMS.model_copy(update={"dataset_id": dataset.id, **ON_FIRST.model_dump()})
    job = service.start_run(db_session, access, params)
    assert not {"reasoning", "text_per_author"} & job.params.keys()
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, job)
    saved = metadata_of(job)
    assert json.loads(saved)["config"]["provenance"]["max_posts_bytes"] == 12_000

    runner.resume(db_session, access, job.id, ON_SECOND)
    work(db_session, job)

    assert job.status == JobStatus.SUCCEEDED
    assert metadata_of(job) == saved
    assert second.options_sent == [second.options]
