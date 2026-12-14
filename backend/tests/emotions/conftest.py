from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from src.config import settings
from src.datasets import service as datasets_service
from src.datasets.models import Dataset
from src.datasets.types import ColumnMapping
from src.emotions import tasks as emotions_tasks
from src.jobs import tasks as jobs_tasks
from src.projects.types import ProjectAccess
from tests.datasets.helpers import AUTHORS_CSV, MAPPING_JSON, POSTS_CSV
from tests.emotions.fake_models import FakeModel, write_fake_models

# Fixtures of the jobs tests that a run through run_job needs.
from tests.jobs.conftest import redis_server, task_sessions  # noqa: F401


@pytest.fixture
def fake_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FakeModel, FakeModel]:
    """Fake sentiment and emotions models in a models folder that settings point at."""
    monkeypatch.setattr(settings, "models_dir", tmp_path)
    return write_fake_models(tmp_path)


@pytest.fixture
def dataset(
    db_session: Session, access: ProjectAccess, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Dataset:
    """The sample dataset (posts p1, p2 and p4), stored under a DATA_DIR of the test's own."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    mapping = ColumnMapping.model_validate_json(MAPPING_JSON)
    uploaded, _ = datasets_service.upload_dataset(
        db_session, access, "Pilot tweets", BytesIO(AUTHORS_CSV), BytesIO(POSTS_CSV), mapping
    )
    return uploaded


@pytest.fixture
def job_sessions(task_sessions: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Open the handler's session on the test's connection too, as run_job's."""
    monkeypatch.setattr(emotions_tasks, "SessionLocal", lambda: jobs_tasks.SessionLocal())
