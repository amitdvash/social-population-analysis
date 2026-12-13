"""An analysis module run end to end through run_job, with a real dataset and job rows (#13)."""

from io import BytesIO
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from sqlalchemy.orm import Session

from src.config import settings
from src.datasets import service as datasets_service
from src.datasets.models import Dataset
from src.datasets.types import ColumnMapping
from src.jobs import runner, tasks
from src.jobs.constants import JOB_TYPES, JobQueue, JobStatus, JobTypeConfig
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.types import ProjectAccess
from tests.datasets.helpers import AUTHORS_CSV, MAPPING_JSON, POSTS_CSV
from tests.jobs import analysis_example
from tests.jobs.analysis_example import ExampleRunParams

pytestmark = pytest.mark.usefixtures("redis_server", "task_sessions")


@pytest.fixture(autouse=True)
def example_module(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setitem(
        JOB_TYPES,
        analysis_example.MODULE.name,
        JobTypeConfig("tests.jobs.analysis_example.run", JobQueue.LIGHT, 60),
    )
    # The handler opens its own session, like a real one; keep it on the test's connection.
    monkeypatch.setattr(analysis_example, "SessionLocal", lambda: tasks.SessionLocal())


@pytest.fixture
def dataset(db_session: Session, access: ProjectAccess) -> Dataset:
    mapping = ColumnMapping.model_validate_json(MAPPING_JSON)
    uploaded, _ = datasets_service.upload_dataset(
        db_session, access, "Pilot tweets", BytesIO(AUTHORS_CSV), BytesIO(POSTS_CSV), mapping
    )
    return uploaded


def run_example(session: Session, access: ProjectAccess, dataset_id: int) -> Job:
    job = runner.enqueue(
        session, access, analysis_example.MODULE.name, ExampleRunParams(dataset_id=dataset_id)
    )
    run_job(job.id, 1)
    session.refresh(job)
    return job


def test_a_module_run_saves_each_batch_and_reports_its_progress(
    db_session: Session, access: ProjectAccess, dataset: Dataset
) -> None:
    job = run_example(db_session, access, dataset.id)

    assert job.status == JobStatus.SUCCEEDED
    assert (job.progress_done, job.progress_total) == (3, 3)
    run_dir = settings.data_dir / "results" / f"job_{job.id}"
    parts = sorted(run_dir.glob("part-*.parquet"))
    assert len(parts) == 3
    rows = [row for part in parts for row in pq.read_table(part).to_pylist()]
    assert rows == [
        {"post_id": "p1", "author_id": "a1", "text_length": 11},
        {"post_id": "p2", "author_id": "a1", "text_length": 11},
        {"post_id": "p4", "author_id": "a2", "text_length": 10},
    ]


def test_a_run_over_a_dataset_of_another_project_fails_as_not_found(
    db_session: Session, access: ProjectAccess, dataset: Dataset
) -> None:
    other = projects_service.create_project(db_session, access.user, "Other")
    other_access = ProjectAccess(project_id=other.id, user=access.user, role=ProjectRole.OWNER)

    job = run_example(db_session, other_access, dataset.id)

    assert job.status == JobStatus.FAILED
    assert job.error_code == "dataset_not_found"
    assert not (settings.data_dir / "results" / f"job_{job.id}").exists()
