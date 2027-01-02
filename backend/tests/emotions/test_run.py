"""An emotions run through run_job, with the real processor on the fake models (#123)."""

import dataclasses
import subprocess
import sys
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest
from sqlalchemy.orm import Session

from src.config import settings
from src.datasets.models import Dataset
from src.emotions import service, tasks
from src.emotions.constants import MODULE, RESULT_SCHEMA
from src.emotions.processor import build_processor
from src.emotions.schemas import EmotionsRunParams
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.constants import JOB_TYPES, JobQueue, JobStatus
from src.jobs.models import Job
from src.jobs.tasks import load_handler, run_job
from src.projects.types import ProjectAccess
from src.shared.pipeline import Processor
from src.shared.result_store import read_run_metadata
from src.shared.types import Batch, BatchResult
from tests.emotions.fake_models import FakeModel
from tests.emotions.helpers import EMOTION_COLUMNS, SENTIMENT_COLUMNS, TOLERANCE

pytestmark = pytest.mark.usefixtures("redis_server", "job_sessions", "fake_models")

POST_TEXTS = {"p1": "Hello world", "p2": "Second post", "p4": "Valid text"}
EXPECTED_PROVENANCE = {
    "models": {
        "Horizon-Labs/multilingual-sentiment-base": "527798bdff86b0e3edf1df2a61361879ca41e7ec",
        "Horizon-Labs/multilingual-emotions-base": "e45e74a580a979d0be0fa6e2576da93e3ce759d2",
    },
    "runtime": "onnxruntime-cpu",
    "weights": "onnx/model.onnx",
    "precision": "fp32",
    "libraries": {"onnxruntime": version("onnxruntime"), "tokenizers": version("tokenizers")},
    "max_length": {"sentiment": 512, "emotions": 256},
    "preprocessing": "1",
}


@pytest.fixture
def one_post_per_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Three batches over the sample dataset, instead of one of 256 posts."""
    monkeypatch.setattr(tasks, "MODULE", dataclasses.replace(MODULE, batch_size=1))


def start_and_run(session: Session, access: ProjectAccess, dataset: Dataset) -> Job:
    params = EmotionsRunParams(dataset_id=dataset.id)
    job = runner.enqueue(session, access, MODULE.name, params, title="Emotions · sample")
    run_job(job.id, 1)
    session.refresh(job)
    return job


def run_dir_of(job: Job) -> Path:
    return settings.data_dir / "results" / f"job_{job.id}"


def stored_rows(job: Job) -> list[dict[str, object]]:
    parts = sorted(run_dir_of(job).glob("part-*.parquet"))
    return [row for part in parts for row in pq.read_table(part).to_pylist()]


def wrap_processor(monkeypatch: pytest.MonkeyPatch, fail_at: int | None) -> list[int]:
    """Wrap the real processor so the test sees which batches it scores, and can fail one."""
    scored: list[int] = []

    def build(params: EmotionsRunParams) -> Processor:
        process = build_processor(params)

        def counting(batch: Batch) -> BatchResult:
            if batch.index == fail_at:
                raise RuntimeError("scoring failed")
            scored.append(batch.index)
            return process(batch)

        return counting

    monkeypatch.setattr(tasks, "build_processor", build)
    return scored


def test_a_run_scores_every_post_and_reports_its_progress(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    fake_models: tuple[FakeModel, FakeModel],
    one_post_per_batch: None,
) -> None:
    job = start_and_run(db_session, access, dataset)

    assert job.status == JobStatus.SUCCEEDED
    assert (job.progress_done, job.progress_total) == (3, 3)
    assert len(list(run_dir_of(job).glob("part-*.parquet"))) == 3
    assert pq.read_schema(next(run_dir_of(job).glob("part-*.parquet"))).equals(
        RESULT_SCHEMA, check_metadata=False
    )
    rows = stored_rows(job)
    assert [row["post_id"] for row in rows] == list(POST_TEXTS)
    sentiment, emotions = fake_models
    for row, text in zip(rows, POST_TEXTS.values(), strict=True):
        np.testing.assert_allclose(
            [row[name] for name in SENTIMENT_COLUMNS], sentiment.expected(text), atol=TOLERANCE
        )
        np.testing.assert_allclose(
            [row[name] for name in EMOTION_COLUMNS], emotions.expected(text), atol=TOLERANCE
        )


def test_the_run_records_its_params_and_provenance(
    db_session: Session, access: ProjectAccess, dataset: Dataset
) -> None:
    job = start_and_run(db_session, access, dataset)

    metadata = read_run_metadata(run_dir_of(job))
    assert metadata is not None
    assert metadata.processor_id == "emotions@1"
    assert metadata.config == {
        "params": {"dataset_id": dataset.id},
        "provenance": EXPECTED_PROVENANCE,
    }


def test_the_run_page_names_the_models_the_run_recorded_or_will_use(
    db_session: Session, access: ProjectAccess, dataset: Dataset, monkeypatch: pytest.MonkeyPatch
) -> None:
    finished = start_and_run(db_session, access, dataset)
    newer = dataclasses.replace(service.EMOTIONS_MODEL, repository="Lab/newer-emotions")
    monkeypatch.setattr(service, "EMOTIONS_MODEL", newer)
    params = EmotionsRunParams(dataset_id=dataset.id)
    queued = runner.enqueue(db_session, access, MODULE.name, params, title="Emotions · sample")

    assert jobs_service.describe_own_params(finished) == [
        ("Models", "multilingual-sentiment-base · multilingual-emotions-base")
    ]
    assert jobs_service.describe_own_params(queued) == [
        ("Models", "multilingual-sentiment-base · newer-emotions")
    ]


def test_a_resume_scores_only_the_batches_that_are_not_finished(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
    one_post_per_batch: None,
) -> None:
    first_attempt = wrap_processor(monkeypatch, fail_at=2)
    job = start_and_run(db_session, access, dataset)
    assert job.status == JobStatus.FAILED
    assert first_attempt == [0, 1]

    second_attempt = wrap_processor(monkeypatch, fail_at=None)
    assert jobs_service.list_resume_options(db_session, access, job.id) == []
    runner.resume(db_session, access, job.id)
    run_job(job.id, 2)

    db_session.refresh(job)
    assert job.status == JobStatus.SUCCEEDED
    assert second_attempt == [2]
    assert (job.progress_done, job.progress_total) == (3, 3)
    assert [row["post_id"] for row in stored_rows(job)] == list(POST_TEXTS)


def change_model_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        tasks, "EMOTIONS_MODEL", dataclasses.replace(tasks.EMOTIONS_MODEL, revision="f" * 40)
    )


def change_module_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tasks, "MODULE", dataclasses.replace(MODULE, version="2"))


def change_library_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tasks, "version", lambda name: "0.0.0")


@pytest.mark.parametrize(
    "change",
    [change_model_revision, change_module_version, change_library_version],
    ids=["model revision", "module version", "library version"],
)
def test_a_resume_after_a_change_fails_before_loading_any_model(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[pytest.MonkeyPatch], None],
) -> None:
    wrap_processor(monkeypatch, fail_at=0)
    job = start_and_run(db_session, access, dataset)
    assert job.status == JobStatus.FAILED
    built: list[object] = []
    monkeypatch.setattr(tasks, "build_processor", lambda params: built.append(params))
    change(monkeypatch)

    runner.resume(db_session, access, job.id)
    run_job(job.id, 2)

    db_session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert job.error_code == "run_config_changed"
    assert built == []


def test_the_job_type_is_the_emotions_handler_on_the_heavy_queue() -> None:
    config = JOB_TYPES[MODULE.name]

    assert config.queue == JobQueue.HEAVY
    assert config.timeout_seconds == 48 * 3600
    assert load_handler(MODULE.name) is tasks.run


def test_the_api_loads_neither_an_ml_library_nor_the_worker_code() -> None:
    code = (
        "import sys, src.main\n"
        "loaded = [m for m in ('torch', 'transformers', 'onnxruntime', 'tokenizers',"
        " 'src.emotions.processor', 'src.emotions.tasks') if m in sys.modules]\n"
        "assert not loaded, loaded\n"
    )

    subprocess.run([sys.executable, "-c", code], check=True, cwd=Path(__file__).parents[2])
