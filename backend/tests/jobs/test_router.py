import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.models import User
from src.jobs import runner
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.jobs.helpers import PARAMS, PARAMS_JSON
from tests.projects.helpers import add_to_project

pytestmark = pytest.mark.usefixtures("job_types", "redis_server")

OWNER_EMAIL = "owner@lab.example"
MISSING_JOB_ID = 999_999


@pytest.fixture
def job(db_session: Session, access: ProjectAccess) -> Job:
    return runner.enqueue(db_session, access, "record", PARAMS)


@pytest.fixture
def other_project(db_session: Session, owner: User) -> Project:
    return projects_service.create_project(db_session, owner, "Other")


def job_url(project_id: int, job_id: int) -> str:
    return f"/api/projects/{project_id}/jobs/{job_id}"


def test_a_member_gets_the_job(
    client: TestClient, db_session: Session, owner: User, project: Project, job: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(job_url(project.id, job.id))

    assert response.status_code == 200
    db_session.refresh(job)
    assert response.json() == {
        "id": job.id,
        "project_id": project.id,
        "type": "record",
        "params": PARAMS_JSON,
        "status": "queued",
        "progress": {"done": 0, "total": None},
        "error": None,
        "requested_by": {"user_id": owner.id, "full_name": owner.full_name},
        "created_at": job.created_at.isoformat().replace("+00:00", "Z"),
        "started_at": None,
        "finished_at": None,
    }


def test_a_failed_job_returns_its_error(
    client: TestClient, db_session: Session, project: Project, job: Job
) -> None:
    job.status, job.error_code, job.error_message = "failed", "invalid_prompt", "No questions."
    db_session.flush()
    log_in(client, OWNER_EMAIL)

    body = client.get(job_url(project.id, job.id)).json()

    assert body["status"] == "failed"
    assert body["error"] == {"code": "invalid_prompt", "message": "No questions."}


def test_a_job_under_another_project_s_path_is_not_found(
    client: TestClient, other_project: Project, job: Job
) -> None:
    # The owner is a member of both projects, so only the job lookup can refuse.
    log_in(client, OWNER_EMAIL)

    response = client.get(job_url(other_project.id, job.id))

    assert response.status_code == 404
    assert response.json()["code"] == "job_not_found"


def test_an_admin_also_gets_404_for_a_job_under_another_project_s_path(
    client: TestClient, db_session: Session, other_project: Project, job: Job
) -> None:
    make_user(db_session, email="admin@lab.example", role=Role.ADMIN)
    log_in(client, "admin@lab.example")

    response = client.get(job_url(other_project.id, job.id))

    assert response.status_code == 404
    assert response.json()["code"] == "job_not_found"


def test_a_missing_job_is_not_found(client: TestClient, project: Project) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(job_url(project.id, MISSING_JOB_ID))

    assert response.status_code == 404
    assert response.json()["code"] == "job_not_found"


def test_a_non_member_is_refused(
    client: TestClient, db_session: Session, project: Project, job: Job
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    response = client.get(job_url(project.id, job.id))

    assert response.status_code == 403


def test_a_plain_member_gets_the_job(
    client: TestClient, db_session: Session, project: Project, job: Job
) -> None:
    member = make_user(db_session, email="member@lab.example")
    add_to_project(db_session, project, member)
    log_in(client, "member@lab.example")

    assert client.get(job_url(project.id, job.id)).status_code == 200
