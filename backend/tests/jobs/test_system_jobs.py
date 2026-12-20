"""A system job (a feature's setup, #196) belongs to no project, so no project route shows it."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.jobs import service
from src.jobs.models import Job
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import OWNER_EMAIL, log_in
from tests.jobs.helpers import enqueue

pytestmark = pytest.mark.usefixtures("job_types", "redis_server")


@pytest.fixture
def system_job(db_session: Session) -> Job:
    job = service.create_system_job(db_session, "record")
    db_session.commit()
    return job


def test_a_system_job_is_in_no_projects_runs(
    client: TestClient,
    db_session: Session,
    project: Project,
    access: ProjectAccess,
    system_job: Job,
) -> None:
    project_job = enqueue(db_session, access)
    log_in(client, OWNER_EMAIL)

    response = client.get(f"/api/projects/{project.id}/jobs")

    assert [job["id"] for job in response.json()["items"]] == [project_job.id]
    assert response.json()["total"] == 1


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("POST", "/resume"), ("POST", "/cancel"), ("GET", "/results?format=csv")],
)
def test_a_system_job_cannot_be_reached_through_a_project(
    client: TestClient,
    db_session: Session,
    project: Project,
    system_job: Job,
    method: str,
    path: str,
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.request(method, f"/api/projects/{project.id}/jobs/{system_job.id}{path}")

    assert (response.status_code, response.json()["code"]) == (404, "job_not_found")
    db_session.refresh(system_job)
    assert system_job.status == "queued"
