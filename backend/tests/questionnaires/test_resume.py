"""A questionnaire run that stops on its provider's quota and goes on elsewhere (#241)."""

import json
from datetime import UTC, datetime

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.accounts.service import remove_llm_key, save_llm_key
from src.clients.llm.exceptions import (
    LLMKeyRejectedError,
    LLMModelBusyError,
    LLMNoCreditError,
    LLMQuotaUsedUpError,
    LLMRequestError,
)
from src.clients.llm.registry import PROVIDERS
from src.config import LLMModel, settings
from src.datasets.models import Dataset
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs import tasks as jobs_tasks
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.jobs.types import LLMChoice
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.questionnaires import service, tasks
from tests.auth_helpers import OWNER_EMAIL, log_in, make_user
from tests.projects.helpers import add_to_project
from tests.questionnaires.helpers import (
    PARAMS,
    FakeProvider,
    as_class,
    outside_provider,
    reply,
    sent_posts,
)

ON_FIRST = LLMChoice(provider="first", model="shared")
ON_SECOND = LLMChoice(provider="second", model="vendor/shared")
OTHER_MODEL = LLMChoice(provider="other", model="different")
QUOTA_USED_UP = LLMQuotaUsedUpError("First", datetime(2027, 1, 1, tzinfo=UTC))
FIRST_AUTHOR, SECOND_AUTHOR = ["Second post", "Hello world"], ["Valid text"]


@pytest.fixture(autouse=True)
def worker_sessions(
    db_session: Session,
    provider: FakeProvider,
    redis_server: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run jobs on the test's connection, with only the providers of this file offered."""
    for module in (tasks, jobs_tasks):
        monkeypatch.setattr(
            module,
            "SessionLocal",
            lambda: Session(
                bind=db_session.connection(),
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            ),
        )
    monkeypatch.setattr(settings, "llm_models", [])
    monkeypatch.setattr(settings, "llm_providers", ["first", "second", "other"])
    other = outside_provider("Other", OTHER_MODEL.model, "different-model")
    monkeypatch.setitem(PROVIDERS, "other", as_class(other))


@pytest.fixture(autouse=True)
def first(monkeypatch: pytest.MonkeyPatch, worker_sessions: None) -> FakeProvider:
    """The provider the runs start with."""
    fake = outside_provider("First", ON_FIRST.model)
    monkeypatch.setitem(PROVIDERS, "first", as_class(fake))
    return fake


@pytest.fixture(autouse=True)
def second(monkeypatch: pytest.MonkeyPatch, worker_sessions: None) -> FakeProvider:
    """Another provider of the same model."""
    fake = outside_provider("Second", ON_SECOND.model)
    monkeypatch.setitem(PROVIDERS, "second", as_class(fake))
    return fake


def save_key(session: Session, user: User, provider: str) -> str:
    key = f"key-of-user-{user.id}-at-{provider}"
    save_llm_key(session, user, provider, SecretStr(key), None)
    return key


@pytest.fixture
def run(db_session: Session, access: ProjectAccess, dataset: Dataset, first: FakeProvider) -> Job:
    """A queued run on the first provider, over two authors, whose starter has keys everywhere."""
    for name in ("first", "second", "other"):
        save_key(db_session, access.user, name)
    params = PARAMS.model_copy(update={"dataset_id": dataset.id, **ON_FIRST.model_dump()})
    return service.start_run(db_session, access, params)


def refuse_after(provider: FakeProvider, answers: int, error: LLMRequestError) -> None:
    """Let the provider answer this many requests in all, and refuse every later one."""

    def respond() -> str:
        if len(provider.calls) > answers:
            raise error
        return reply()

    provider.respond = respond


def work(session: Session, job: Job) -> Job:
    """Run the job's current attempt as a worker would, then reload it."""
    session.refresh(job)
    run_job(job.id, job.attempt)
    session.refresh(job)
    return job


def providers_by_author(job: Job) -> dict[str, str]:
    parts = jobs_service.run_directory(job.id).glob("part-*.parquet")
    rows = pa.concat_tables(pq.read_table(part) for part in parts).to_pylist()
    return {row["author_id"]: row["provider"] for row in rows}


def metadata_of(job: Job) -> str:
    return (jobs_service.run_directory(job.id) / "metadata.json").read_text()


@pytest.mark.parametrize(
    "error",
    [
        QUOTA_USED_UP,
        LLMNoCreditError("First"),
        LLMKeyRejectedError("First"),
        LLMModelBusyError("First", None),
    ],
)
def test_the_answer_that_used_up_the_quota_is_saved_and_the_run_stops_with_the_reason(
    db_session: Session, run: Job, first: FakeProvider, error: LLMRequestError
) -> None:
    refuse_after(first, 1, error)

    work(db_session, run)

    assert (run.status, run.error_code, run.error_message) == (
        JobStatus.STOPPED,
        error.code,
        error.message,
    )
    assert (run.progress_done, run.progress_total) == (1, 2)
    assert providers_by_author(run) == {"a1": "first"}


def test_a_quota_that_ends_with_the_last_author_leaves_a_finished_run(
    db_session: Session, run: Job, first: FakeProvider
) -> None:
    refuse_after(first, 2, QUOTA_USED_UP)

    work(db_session, run)

    assert (run.status, run.error_code) == (JobStatus.SUCCEEDED, None)


def test_the_run_goes_on_with_another_provider_and_the_resumers_own_key(
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    run: Job,
    first: FakeProvider,
    second: FakeProvider,
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    params, metadata = dict(run.params), metadata_of(run)
    resumer = make_user(db_session, email="resumer@lab.example")
    add_to_project(db_session, project, resumer)
    key = save_key(db_session, resumer, "second")

    runner.resume(db_session, access.model_copy(update={"user": resumer}), run.id, ON_SECOND)
    work(db_session, run)

    assert run.status == JobStatus.SUCCEEDED
    assert [(sent_posts(call), call["model"]) for call in second.calls] == [
        (SECOND_AUTHOR, "vendor/shared")
    ]
    assert second.api_keys == [key]
    assert providers_by_author(run) == {"a1": "first", "a2": "second"}
    # How the run started stays, and no key is stored with it.
    assert (run.params, metadata_of(run)) == (params, metadata)
    assert "key-of-user" not in metadata + json.dumps(params)
    attempts = [timed.attempt for timed in jobs_service.list_attempts(db_session, run.id)]
    assert [(item.requested_by, item.llm_provider, item.llm_model) for item in attempts] == [
        (access.user.id, "first", "shared"),
        (resumer.id, "second", "vendor/shared"),
    ]


def test_a_resume_without_a_choice_sends_the_same_provider_only_the_unfinished_authors(
    db_session: Session, access: ProjectAccess, run: Job, first: FakeProvider
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    first.calls.clear()
    first.respond = reply

    runner.resume(db_session, access, run.id)
    work(db_session, run)

    assert run.status == JobStatus.SUCCEEDED
    assert [sent_posts(call) for call in first.calls] == [SECOND_AUTHOR]


def test_a_run_that_stopped_before_it_saved_anything_starts_with_another_provider(
    db_session: Session,
    access: ProjectAccess,
    run: Job,
    first: FakeProvider,
    second: FakeProvider,
) -> None:
    remove_llm_key(db_session, access.user, "first", None)
    work(db_session, run)
    assert (run.status, run.error_code) == (JobStatus.STOPPED, "llm_key_missing")
    assert not jobs_service.run_directory(run.id).exists()

    refuse_after(second, 1, LLMNoCreditError("Second"))
    runner.resume(db_session, access, run.id, ON_SECOND)
    work(db_session, run)
    assert (run.status, run.error_code) == (JobStatus.STOPPED, "llm_no_credit")

    # And back at the provider it was started for.
    save_key(db_session, access.user, "first")
    runner.resume(db_session, access, run.id, ON_FIRST)
    work(db_session, run)

    assert run.status == JobStatus.SUCCEEDED
    assert providers_by_author(run) == {"a1": "second", "a2": "first"}
    assert len(first.calls) == 1


def test_removing_the_key_stops_the_run_before_its_next_author(
    db_session: Session, access: ProjectAccess, run: Job, first: FakeProvider
) -> None:
    def remove_the_key_and_answer() -> str:
        remove_llm_key(db_session, access.user, "first", None)
        return reply()

    first.respond = remove_the_key_and_answer

    work(db_session, run)

    assert (run.status, run.error_code) == (JobStatus.STOPPED, "llm_key_missing")
    assert [sent_posts(call) for call in first.calls] == [FIRST_AUTHOR]
    assert providers_by_author(run) == {"a1": "first"}


def test_a_model_its_provider_stopped_offering_goes_on_elsewhere(
    db_session: Session,
    access: ProjectAccess,
    run: Job,
    first: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    monkeypatch.setattr(settings, "llm_providers", ["second", "other"])

    options = jobs_service.list_resume_options(db_session, access, run.id)
    runner.resume(db_session, access, run.id, ON_SECOND)
    work(db_session, run)

    assert [(option.provider, option.is_current) for option in options] == [("second", False)]
    assert run.status == JobStatus.SUCCEEDED


def test_the_worker_refuses_another_model_too(
    db_session: Session, run: Job, first: FakeProvider
) -> None:
    [attempt] = jobs_service.list_attempts(db_session, run.id)
    attempt.attempt.llm_provider, attempt.attempt.llm_model = "other", "different"
    db_session.commit()

    work(db_session, run)

    assert (run.status, run.error_code) == (JobStatus.FAILED, "run_config_changed")


def resume_url(project: Project, job: Job) -> str:
    return f"/api/projects/{project.id}/jobs/{job.id}/resume"


def test_the_api_offers_only_the_same_model_and_refuses_another(
    client: TestClient, db_session: Session, project: Project, run: Job, first: FakeProvider
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    log_in(client, OWNER_EMAIL)

    options = client.get(f"{resume_url(project, run)}-options").json()
    refused = client.post(resume_url(project, run), json=OTHER_MODEL.model_dump())

    assert options[0] == {
        "provider": "first",
        "provider_label": "First",
        "model": "shared",
        "label": "Shared",
        "price": "paid",
        "sends_posts_out": True,
        "needs_own_key": True,
        "unavailable_code": None,
        "unavailable_reason": None,
        "is_current": True,
    }
    assert [(option["provider"], option["is_current"]) for option in options[1:]] == [
        ("second", False)
    ]
    assert (refused.status_code, refused.json()["code"]) == (409, "resume_model_not_allowed")


def test_a_member_without_a_key_is_sent_to_settings(
    client: TestClient, db_session: Session, project: Project, run: Job, first: FakeProvider
) -> None:
    refuse_after(first, 1, QUOTA_USED_UP)
    work(db_session, run)
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)
    log_in(client, "member@lab.example")

    options = client.get(f"{resume_url(project, run)}-options").json()
    refused = client.post(resume_url(project, run))

    assert {option["unavailable_code"] for option in options} == {"missing_key"}
    assert (refused.status_code, refused.json()["code"]) == (409, "llm_key_missing")
    assert "Settings > LLM account" in refused.json()["message"]


def test_a_key_that_can_no_longer_be_read_stops_the_run_and_refuses_the_resume(
    client: TestClient,
    db_session: Session,
    project: Project,
    run: Job,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "api_keys_secret", SecretStr("another secret" * 4))
    work(db_session, run)
    log_in(client, OWNER_EMAIL)

    options = client.get(f"{resume_url(project, run)}-options").json()
    refused = client.post(resume_url(project, run))

    assert (run.status, run.error_code) == (JobStatus.STOPPED, "unreadable_llm_key")
    assert {option["unavailable_code"] for option in options} == {"missing_key"}
    assert "Enter it again" in options[0]["unavailable_reason"]
    assert (refused.status_code, refused.json()["code"]) == (409, "unreadable_llm_key")
    db_session.refresh(run)
    assert (run.status, run.attempt) == (JobStatus.STOPPED, 1)


def test_a_run_on_a_local_model_resumes_only_on_that_model(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local = [LLMModel(provider="fake", model=name, label=name) for name in ("test-model", "big")]
    monkeypatch.setattr(settings, "llm_models", local)
    params = PARAMS.model_copy(update={"dataset_id": dataset.id})
    job = service.start_run(db_session, access, params)

    options = jobs_service.list_resume_options(db_session, access, job.id)

    assert [(option.model, option.needs_own_key, option.is_current) for option in options] == [
        ("test-model", False, True)
    ]
