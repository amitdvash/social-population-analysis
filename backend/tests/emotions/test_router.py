"""POST /api/projects/{project_id}/emotions/runs (#123)."""

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.datasets.models import Dataset
from src.jobs.constants import JobQueue
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.models import Project
from tests.auth_helpers import OWNER_EMAIL, log_in, make_user
from tests.jobs.helpers import queued_jobs

pytestmark = pytest.mark.usefixtures("redis_server")


def runs_url(project_id: int) -> str:
    return f"/api/projects/{project_id}/emotions/runs"


def assert_nothing_queued(session: Session, server: FakeServer) -> None:
    assert session.scalar(select(func.count()).select_from(Job)) == 0
    assert queued_jobs(server, JobQueue.HEAVY) == []
    assert queued_jobs(server, JobQueue.LIGHT) == []


def test_a_member_starts_a_run_that_waits_on_the_heavy_queue(
    client: TestClient,
    db_session: Session,
    redis_server: FakeServer,
    owner: User,
    project: Project,
    dataset: Dataset,
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(project.id), json={"dataset_id": dataset.id})

    assert response.status_code == 201
    body = response.json()
    job = db_session.get_one(Job, body["id"])
    assert body["type"] == "emotions"
    assert body["title"] == f"Emotions · {dataset.name}"
    assert body["params"] == {"dataset_id": dataset.id}
    assert body["status"] == "queued"
    assert body["requested_by"] == {"user_id": owner.id, "full_name": owner.full_name}
    assert job.params == {"dataset_id": dataset.id}
    [queued] = queued_jobs(redis_server, JobQueue.HEAVY)
    assert queued.args == (job.id, 1)
    assert queued_jobs(redis_server, JobQueue.LIGHT) == []


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({}, id="missing dataset_id"),
        pytest.param({"dataset_id": "first"}, id="dataset_id is not a number"),
        pytest.param({"dataset_id": 1, "model": "other"}, id="unknown field"),
    ],
)
def test_invalid_parameters_are_rejected_and_nothing_is_queued(
    client: TestClient,
    db_session: Session,
    redis_server: FakeServer,
    project: Project,
    body: dict[str, object],
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(project.id), json=body)

    assert response.status_code == 422
    assert_nothing_queued(db_session, redis_server)


def test_a_missing_dataset_is_not_found_and_nothing_is_queued(
    client: TestClient, db_session: Session, redis_server: FakeServer, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(project.id), json={"dataset_id": 999_999})

    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"
    assert_nothing_queued(db_session, redis_server)


def test_a_dataset_of_another_project_is_not_found_and_nothing_is_queued(
    client: TestClient,
    db_session: Session,
    redis_server: FakeServer,
    owner: User,
    dataset: Dataset,
) -> None:
    other = projects_service.create_project(db_session, owner, "Other")
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(other.id), json={"dataset_id": dataset.id})

    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"
    assert_nothing_queued(db_session, redis_server)


def test_a_non_member_is_refused_and_nothing_is_queued(
    client: TestClient,
    db_session: Session,
    redis_server: FakeServer,
    project: Project,
    dataset: Dataset,
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    response = client.post(runs_url(project.id), json={"dataset_id": dataset.id})

    assert response.status_code == 403
    assert_nothing_queued(db_session, redis_server)
