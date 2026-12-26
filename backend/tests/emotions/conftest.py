import dataclasses
from io import BytesIO
from pathlib import Path

import pytest
from fakeredis import FakeServer
from sqlalchemy.orm import Session

from src.config import settings
from src.datasets import service as datasets_service
from src.datasets.models import Dataset
from src.datasets.types import ColumnMapping
from src.emotions import tasks as emotions_tasks
from src.emotions.constants import MODULE
from src.emotions.schemas import EmotionsRunParams
from src.jobs import runner
from src.jobs import tasks as jobs_tasks
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.projects.types import ProjectAccess
from src.shared.analysis import PopulationChoice
from tests.conftest import TurnOnFeatures
from tests.datasets.helpers import AUTHORS_CSV, MAPPING_JSON, POSTS_CSV
from tests.emotions.fake_models import FakeModel, write_fake_models
from tests.emotions.helpers import (
    CAMP_AUTHORS,
    CAMP_POSTS,
    CAMP_TIMES,
    POPULATION_MAPPING,
    PostTimes,
    RunScored,
    ScoredPosts,
    posts_csv,
    storing,
)

# Fixtures of the jobs tests that a run through run_job needs.
from tests.jobs.conftest import task_sessions  # noqa: F401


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


@pytest.fixture
def run_scored(
    db_session: Session,
    access: ProjectAccess,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    redis_server: FakeServer,  # noqa: F811
    job_sessions: None,
) -> RunScored:
    """Upload authors (author_id,camp) and posts, and run emotions storing the given scores.

    A post not in created_at is given a time in 2001, in the order of posts. populations
    limits the run to them, as its params.

    Two posts per batch, so a run has several part files.
    """
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(emotions_tasks, "MODULE", dataclasses.replace(MODULE, batch_size=2))

    def run(
        authors_csv: bytes,
        posts: ScoredPosts,
        created_at: PostTimes | None = None,
        populations: list[PopulationChoice] | None = None,
    ) -> Job:
        uploaded, _ = datasets_service.upload_dataset(
            db_session,
            access,
            "Scored",
            BytesIO(authors_csv),
            BytesIO(posts_csv(posts, created_at)),
            POPULATION_MAPPING,
        )
        monkeypatch.setattr(emotions_tasks, "build_processor", storing(posts))
        job = runner.enqueue(
            db_session,
            access,
            MODULE.name,
            EmotionsRunParams(dataset_id=uploaded.id, populations=populations),
            title="Emotions · Scored",
        )
        jobs_tasks.run_job(job.id, 1)
        db_session.refresh(job)
        assert job.status == JobStatus.SUCCEEDED
        return job

    return run


@pytest.fixture
def camp_run(run_scored: RunScored) -> Job:
    """Two populations, and two authors without one."""
    return run_scored(CAMP_AUTHORS, CAMP_POSTS)


@pytest.fixture
def dated_camp_run(run_scored: RunScored) -> Job:
    """camp_run's posts at CAMP_TIMES."""
    return run_scored(CAMP_AUTHORS, CAMP_POSTS, CAMP_TIMES)


@pytest.fixture(autouse=True)
def emotions_on(turn_on_features: TurnOnFeatures) -> None:
    turn_on_features("emotions")
