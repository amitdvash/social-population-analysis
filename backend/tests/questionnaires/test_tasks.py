"""The questionnaire job's handler, run over a real dataset with a fake LLM."""

import json
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.accounts.service import save_llm_key
from src.clients.llm.exceptions import LLMKeyMissingError, LLMUnavailableError
from src.clients.llm.registry import PROVIDERS
from src.config import LLMModel, settings
from src.datasets.models import Dataset
from src.jobs import service as jobs_service
from src.jobs import tasks as jobs_tasks
from src.jobs.constants import JOB_TYPES, JobStatus
from src.jobs.tasks import load_handler, run_job
from src.jobs.types import JobContext
from src.projects.types import ProjectAccess
from src.questionnaires import processor, tasks
from src.questionnaires.constants import MAX_POSTS_BYTES, MODULE, PROMPT_VERSION
from src.questionnaires.exceptions import LLMModelNotAllowedError
from src.questionnaires.service import load_questionnaire
from src.questionnaires.types import Questionnaire
from src.shared.exceptions import RunConfigChangedError
from tests.auth_helpers import make_user
from tests.clients.llm.helpers import with_models
from tests.questionnaires.helpers import ITEM_IDS, PARAMS, FakeProvider, reply, sent_posts


@pytest.fixture
def progress() -> list[tuple[int, int | None]]:
    return []


@pytest.fixture
def context(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    progress: list[tuple[int, int | None]],
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> JobContext:
    """A job over the sample dataset, in which two authors have posts."""
    allowed = LLMModel(provider=PARAMS.provider, model=PARAMS.model, label="Test")
    monkeypatch.setattr(settings, "llm_models", [allowed])
    monkeypatch.setattr(
        tasks,
        "SessionLocal",
        lambda: Session(bind=db_session.connection(), join_transaction_mode="create_savepoint"),
    )

    def report_progress(done: int, total: int | None, *, starts_new_batches: bool = False) -> None:
        if not starts_new_batches:
            progress.append((done, total))

    return JobContext(
        job_id=1,
        project_id=access.project_id,
        requested_by=access.user.id,
        params=PARAMS.model_copy(update={"dataset_id": dataset.id}).model_dump(mode="json"),
        run_dir=data_dir / "run",
        report_progress=report_progress,
    )


def test_the_job_type_runs_this_handler() -> None:
    assert MODULE.name in JOB_TYPES
    assert load_handler(MODULE.name) is tasks.run


def test_a_run_is_saved_and_resumes_without_new_calls(
    context: JobContext, provider: FakeProvider, progress: list[tuple[int, int | None]]
) -> None:
    tasks.run(context)
    tasks.run(context)

    assert [sent_posts(call) for call in provider.calls] == [
        ["Second post", "Hello world"],
        ["Valid text"],
    ]
    assert progress == [(1, 2), (2, 2)] * 2
    parts = sorted(context.run_dir.glob("part-*.parquet"))
    rows = pa.concat_tables(pq.read_table(part) for part in parts).to_pylist()
    assert [(row["author_id"], row["item_id"]) for row in rows] == [
        (author_id, item_id) for author_id in ("a1", "a2") for item_id in ITEM_IDS
    ]


def test_a_run_records_what_its_answers_depend_on(
    context: JobContext, provider: FakeProvider
) -> None:
    tasks.run(context)

    config = json.loads((context.run_dir / "metadata.json").read_text())["config"]
    provenance = config["provenance"]
    assert config["params"] == context.params
    assert len(provenance.pop("prompt_sha256")) == 64
    saved = Questionnaire.model_validate(provenance.pop("questionnaire"))
    assert saved == load_questionnaire("big_five_demo")
    assert provenance == {
        "prompt_version": PROMPT_VERSION,
        "questionnaire_version": 2,
        "min_words": 1,
        "max_posts_bytes": MAX_POSTS_BYTES,
        "llm": {"provider": "fake", "model": "test-model"},
        "llm_options": {"temperature": 0},
        "model_id": "fake/test-model",
        "model_revision": "sha-1",
    }


def test_a_run_from_before_the_minimum_was_a_choice_resumes_with_the_100_words_it_required(
    context: JobContext, provider: FakeProvider
) -> None:
    params = {key: value for key, value in context.params.items() if key != "min_words"}
    old = context.model_copy(update={"params": params})
    tasks.run(old)
    metadata = (old.run_dir / "metadata.json").read_text()
    config = json.loads(metadata)["config"]
    assert config["params"] == params
    assert config["provenance"]["min_words"] == 100
    next(old.run_dir.glob("part-*.parquet")).unlink()

    tasks.run(old)

    assert (old.run_dir / "metadata.json").read_text() == metadata
    assert provider.calls == []


def test_a_resume_after_an_outage_sends_only_the_authors_without_results(
    context: JobContext, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(processor, "RETRY_DELAYS", ())

    def respond_to_the_first_author_only() -> str:
        if len(provider.calls) > 1:
            raise LLMUnavailableError("down")
        return reply()

    provider.respond = respond_to_the_first_author_only
    with pytest.raises(LLMUnavailableError):
        tasks.run(context)
    provider.calls.clear()
    provider.respond = reply

    tasks.run(context)

    assert [sent_posts(call) for call in provider.calls] == [["Valid text"]]


def test_a_resume_asks_the_questionnaire_the_run_started_with(
    context: JobContext, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    tasks.run(context)
    last_part = max(context.run_dir.glob("part-*.parquet"))
    last_part.unlink()
    current = load_questionnaire("big_five_demo")
    reworded = current.items[0].model_copy(update={"text": "A new wording."})
    edited = current.model_copy(update={"items": [reworded, *current.items[1:]]})
    monkeypatch.setattr(tasks, "load_questionnaire", lambda _: edited)
    provider.calls.clear()

    tasks.run(context)

    [call] = provider.calls
    assert current.items[0].text in call["user"]


def test_a_run_on_a_model_taken_off_the_list_does_not_resume(
    context: JobContext, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "llm_models", [])

    with pytest.raises(LLMModelNotAllowedError):
        tasks.run(context)

    assert provider.calls == []


def test_every_attempt_sends_the_key_of_the_user_who_started_or_resumed_it(
    context: JobContext,
    db_session: Session,
    provider: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plans: list[str | None] = []

    def parallel_requests(model: str, api_key: SecretStr | None) -> int:
        plans.append(api_key.get_secret_value() if api_key else None)
        return 1

    monkeypatch.setattr(provider, "parallel_requests", parallel_requests)
    monkeypatch.setattr(FakeProvider, "needs_api_key", True)
    monkeypatch.setattr(settings, "llm_providers", ["fake"])
    monkeypatch.setattr(processor, "RETRY_DELAYS", ())
    starter = db_session.get_one(User, context.requested_by)
    resumer = make_user(db_session, email="resumer@lab.example")
    save_llm_key(db_session, starter, "fake", SecretStr("key-of-the-starter"), None)

    def respond_to_the_first_author_only() -> str:
        if len(provider.calls) > 1:
            raise LLMUnavailableError("down")
        return reply()

    provider.respond = respond_to_the_first_author_only
    with pytest.raises(LLMUnavailableError):
        tasks.run(context)
    provider.respond = reply
    resumed = context.model_copy(update={"requested_by": resumer.id})
    with pytest.raises(LLMKeyMissingError):
        tasks.run(resumed)
    save_llm_key(db_session, resumer, "fake", SecretStr("key-of-the-resumer"), None)
    tasks.run(resumed)

    assert provider.api_keys == ["key-of-the-starter"] * 2 + ["key-of-the-resumer"]
    # The account whose limits decide how many requests may be sent is the same one.
    assert set(plans) == {"key-of-the-starter", "key-of-the-resumer"}
    assert plans[-1] == "key-of-the-resumer"
    for path in context.run_dir.iterdir():
        assert b"key-of-the" not in path.read_bytes()


def outside_params(context: JobContext, provider: str) -> dict[str, object]:
    return {**context.params, "provider": provider, "model": "openai/gpt-oss-20b"}


@pytest.mark.parametrize("name", ["openrouter", "groq"])
def test_a_questionnaire_runs_from_end_to_end_through_an_outside_provider(
    context: JobContext,
    db_session: Session,
    access: ProjectAccess,
    redis_server: object,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        message = {"role": "assistant", "content": reply()}
        body = {"model": "openai/gpt-oss-20b-2508", "choices": [{"message": message}]}
        return httpx.Response(200, json=body)

    class Mocked(PROVIDERS[name]):
        def __init__(self) -> None:
            super().__init__(with_models(answer))

    monkeypatch.setitem(PROVIDERS, name, Mocked)
    monkeypatch.setattr(settings, "llm_models", [])
    monkeypatch.setattr(settings, "llm_providers", [name])
    # The threads that read the key share the test's one database connection with the run.
    monkeypatch.setattr(settings, "llm_parallel_requests", 1)
    monkeypatch.setattr(jobs_tasks, "SessionLocal", tasks.SessionLocal)
    key = "sk-the-users-own-key-0123456789"
    save_llm_key(db_session, access.user, name, SecretStr(key), None)
    job = jobs_service.create_job(
        db_session, access, MODULE.name, outside_params(context, name), title="A run"
    )

    run_job(job.id, job.attempt)

    db_session.refresh(job)
    assert (job.status, job.error_message) == (JobStatus.SUCCEEDED, None)
    assert [request.headers["authorization"] for request in requests] == [f"Bearer {key}"] * 2
    run_dir = jobs_service.run_directory(job.id)
    rows = pa.concat_tables(pq.read_table(p) for p in run_dir.glob("part-*.parquet")).to_pylist()
    assert {(row["status"], row["provider"], row["model_reported"]) for row in rows} == {
        ("answered", name, "openai/gpt-oss-20b-2508")
    }
    provenance = json.loads((run_dir / "metadata.json").read_text())["config"]["provenance"]
    assert (provenance["model_id"], provenance["model_revision"]) == ("gpt-oss-20b", None)


def test_a_run_on_a_provider_that_is_no_longer_allowed_does_not_resume(
    context: JobContext,
) -> None:
    with pytest.raises(LLMModelNotAllowedError):
        tasks.run(context.model_copy(update={"params": outside_params(context, "groq")}))


def test_a_failure_of_the_handler_is_saved_on_the_job(
    context: JobContext,
    db_session: Session,
    access: ProjectAccess,
    provider: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(jobs_tasks, "SessionLocal", tasks.SessionLocal)
    params = {**context.params, "questionnaire_id": "missing"}
    job = jobs_service.create_job(db_session, access, MODULE.name, params, title="A run")

    run_job(job.id, job.attempt)

    db_session.refresh(job)
    assert (job.status, job.error_code) == (JobStatus.FAILED, "questionnaire_not_found")


def test_a_run_does_not_resume_on_other_model_weights(
    context: JobContext, provider: FakeProvider
) -> None:
    tasks.run(context)
    calls = len(provider.calls)
    provider.revision = "sha-2"

    with pytest.raises(RunConfigChangedError):
        tasks.run(context)

    assert len(provider.calls) == calls
