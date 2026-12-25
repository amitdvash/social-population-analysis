"""An emotions run identical to an active one is refused (#225)."""

from datetime import UTC, datetime
from io import BytesIO
from typing import Any

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.datasets import service as datasets_service
from src.datasets.models import Dataset
from src.datasets.types import ColumnMapping
from src.jobs import service as jobs_service
from src.jobs.constants import STALE_AFTER, JobQueue
from src.jobs.models import Job
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import OWNER_EMAIL, log_in
from tests.datasets.helpers import AUTHORS_CSV, MAPPING_JSON, POSTS_CSV
from tests.jobs.helpers import queued_jobs

pytestmark = pytest.mark.usefixtures("redis_server")

SAMPLE = [{"population": None, "authors": 1}]


def runs_url(project_id: int) -> str:
    return f"/api/projects/{project_id}/emotions/runs"


def start(
    client: TestClient, project: Project, body: dict[str, object]
) -> tuple[int, dict[str, Any]]:
    response = client.post(runs_url(project.id), json=body)
    return response.status_code, response.json()


def job_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Job)) or 0


@pytest.fixture
def other_dataset(db_session: Session, access: ProjectAccess, dataset: Dataset) -> Dataset:
    """A second dataset of the project, from the same files, stored where `dataset` stores."""
    mapping = ColumnMapping.model_validate_json(MAPPING_JSON)
    uploaded, _ = datasets_service.upload_dataset(
        db_session, access, "Pilot tweets again", BytesIO(AUTHORS_CSV), BytesIO(POSTS_CSV), mapping
    )
    return uploaded


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({}, id="every author"),
        pytest.param({"populations": SAMPLE}, id="a sample"),
    ],
)
def test_a_run_identical_to_an_active_one_is_refused_and_names_it(
    client: TestClient,
    db_session: Session,
    redis_server: FakeServer,
    project: Project,
    dataset: Dataset,
    body: dict[str, object],
) -> None:
    log_in(client, OWNER_EMAIL)
    status, first = start(client, project, {"dataset_id": dataset.id, **body})
    assert status == 201

    status, refused = start(client, project, {"dataset_id": dataset.id, **body})

    assert status == 409
    assert refused["code"] == "same_run_active"
    assert f"run #{first['id']}" in refused["message"]
    assert refused["details"] == {"run_id": first["id"]}
    assert job_count(db_session) == 1
    assert len(queued_jobs(redis_server, JobQueue.HEAVY)) == 1


@pytest.mark.parametrize(
    ("second_seed", "expected_status"),
    [
        pytest.param(7, 409, id="the same seed"),
        pytest.param(None, 409, id="no seed"),
        pytest.param(8, 201, id="another seed"),
    ],
)
def test_a_sample_with_its_own_seed_repeats_only_the_same_seed(
    client: TestClient,
    project: Project,
    dataset: Dataset,
    second_seed: int | None,
    expected_status: int,
) -> None:
    log_in(client, OWNER_EMAIL)
    sample = {"dataset_id": dataset.id, "populations": SAMPLE}
    status, _ = start(client, project, {**sample, "sample_seed": 7})
    assert status == 201

    second = sample if second_seed is None else {**sample, "sample_seed": second_seed}
    status, _ = start(client, project, second)

    assert status == expected_status


def test_a_run_of_another_dataset_starts(
    client: TestClient, project: Project, dataset: Dataset, other_dataset: Dataset
) -> None:
    log_in(client, OWNER_EMAIL)
    start(client, project, {"dataset_id": dataset.id})

    status, _ = start(client, project, {"dataset_id": other_dataset.id})

    assert status == 201


def test_a_run_of_other_authors_on_the_same_dataset_starts(
    client: TestClient, project: Project, dataset: Dataset
) -> None:
    log_in(client, OWNER_EMAIL)
    start(client, project, {"dataset_id": dataset.id})

    status, _ = start(client, project, {"dataset_id": dataset.id, "populations": SAMPLE})

    assert status == 201


def test_the_same_run_starts_again_once_the_first_is_cancelled(
    client: TestClient, project: Project, dataset: Dataset
) -> None:
    log_in(client, OWNER_EMAIL)
    _, first = start(client, project, {"dataset_id": dataset.id})
    cancelled = client.post(f"/api/projects/{project.id}/jobs/{first['id']}/cancel")
    assert cancelled.status_code == 200

    status, _ = start(client, project, {"dataset_id": dataset.id})

    assert status == 201


def test_the_same_run_starts_again_once_the_first_succeeded(
    client: TestClient, db_session: Session, project: Project, dataset: Dataset
) -> None:
    log_in(client, OWNER_EMAIL)
    _, first = start(client, project, {"dataset_id": dataset.id})
    jobs_service.mark_running(db_session, first["id"], 1)
    jobs_service.mark_succeeded(db_session, first["id"], 1)

    status, _ = start(client, project, {"dataset_id": dataset.id})

    assert status == 201


def test_a_running_run_whose_worker_stopped_does_not_block_the_same_run(
    client: TestClient, db_session: Session, project: Project, dataset: Dataset
) -> None:
    log_in(client, OWNER_EMAIL)
    _, first = start(client, project, {"dataset_id": dataset.id})
    job = jobs_service.mark_running(db_session, first["id"], 1)
    assert job is not None
    job.heartbeat_at = datetime.now(UTC) - STALE_AFTER * 2
    db_session.commit()

    status, _ = start(client, project, {"dataset_id": dataset.id})

    assert status == 201
    db_session.refresh(job)
    assert job.status == "interrupted"
