"""The questionnaire job's handler, run over a real dataset with a fake LLM."""

import json
from io import BytesIO
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy.orm import Session

from src.clients.llm.exceptions import LLMUnavailableError
from src.config import settings
from src.datasets.service import upload_dataset
from src.datasets.types import ColumnMapping
from src.jobs import service as jobs_service
from src.jobs import tasks as jobs_tasks
from src.jobs.constants import JOB_TYPES, JobStatus
from src.jobs.tasks import load_handler, run_job
from src.jobs.types import JobContext
from src.projects.types import ProjectAccess
from src.questionnaires import processor, tasks
from src.questionnaires.constants import MAX_POSTS_BYTES, MIN_WORDS, MODULE, PROMPT_VERSION
from src.shared.exceptions import RunConfigChangedError
from tests.datasets.helpers import AUTHORS_CSV, MAPPING_JSON, POSTS_CSV
from tests.questionnaires.helpers import ITEM_IDS, PARAMS, FakeProvider, reply, sent_posts


@pytest.fixture
def progress() -> list[tuple[int, int | None]]:
    return []


@pytest.fixture
def context(
    db_session: Session,
    access: ProjectAccess,
    progress: list[tuple[int, int | None]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> JobContext:
    """A job over the sample dataset, in which two authors have posts."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(
        tasks,
        "SessionLocal",
        lambda: Session(bind=db_session.connection(), join_transaction_mode="create_savepoint"),
    )
    dataset, _ = upload_dataset(
        db_session,
        access,
        "Pilot tweets",
        BytesIO(AUTHORS_CSV),
        BytesIO(POSTS_CSV),
        ColumnMapping.model_validate_json(MAPPING_JSON),
    )
    return JobContext(
        job_id=1,
        project_id=access.project_id,
        params=PARAMS.model_copy(update={"dataset_id": dataset.id}).model_dump(mode="json"),
        run_dir=tmp_path / "run",
        report_progress=lambda done, total: progress.append((done, total)),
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
    assert progress == [(1, None), (2, None)] * 2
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
    assert len({provenance.pop("prompt_sha256"), provenance.pop("questionnaire_sha256")}) == 2
    assert provenance == {
        "prompt_version": PROMPT_VERSION,
        "questionnaire_version": 2,
        "min_words": MIN_WORDS,
        "max_posts_bytes": MAX_POSTS_BYTES,
        "llm_options": {"temperature": 0},
        "model_revision": "sha-1",
    }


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


def test_a_failure_of_the_handler_is_saved_on_the_job(
    context: JobContext,
    db_session: Session,
    access: ProjectAccess,
    provider: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(jobs_tasks, "SessionLocal", tasks.SessionLocal)
    params = {**context.params, "questionnaire_id": "missing"}
    job = jobs_service.create_job(db_session, access, MODULE.name, params)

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
