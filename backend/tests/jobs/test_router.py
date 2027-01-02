from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.models import User
from src.jobs.constants import STALE_AFTER
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.constants import ProjectRole
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.jobs.helpers import PARAMS_JSON, TITLE, db_now, enqueue
from tests.projects.helpers import add_to_project

pytestmark = pytest.mark.usefixtures("job_types", "redis_server")

OWNER_EMAIL = "owner@lab.example"
MISSING_JOB_ID = 999_999


@pytest.fixture
def job(db_session: Session, access: ProjectAccess) -> Job:
    return enqueue(db_session, access)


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
        "title": TITLE,
        "params": PARAMS_JSON,
        "status": "queued",
        "progress": {"done": 0, "total": None},
        "error": None,
        "requested_by": {"user_id": owner.id, "full_name": owner.full_name},
        "attempt": 1,
        "created_at": job.created_at.isoformat().replace("+00:00", "Z"),
        "queued_at": job.queued_at.isoformat().replace("+00:00", "Z"),
        "started_at": None,
        "finished_at": None,
        "attempts": [
            {
                "attempt": 1,
                "queued_at": job.queued_at.isoformat().replace("+00:00", "Z"),
                "started_at": None,
                "ended_at": None,
                "outcome": None,
                "provider_label": None,
                "batches_at_start": None,
                "processing_seconds": None,
                "running_seconds": 0,
            }
        ],
        "running_seconds": 0,
        "can_delete": False,
        "own_parameters": None,
    }


def test_a_job_type_words_its_own_parameters_for_the_run_page_only(
    client: TestClient, db_session: Session, access: ProjectAccess, project: Project
) -> None:
    job = enqueue(db_session, access, "with_description")
    log_in(client, OWNER_EMAIL)

    detail = client.get(job_url(project.id, job.id)).json()
    [listed] = client.get(jobs_url(project.id)).json()["items"]

    assert detail["own_parameters"] == [
        {"label": "Questions", "value": "Is this post political?"},
    ]
    assert detail["params"] == PARAMS_JSON
    assert "own_parameters" not in listed


def test_the_job_list_returns_each_run_s_title(
    client: TestClient, project: Project, job: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    body = client.get(f"/api/projects/{project.id}/jobs").json()

    assert [item["title"] for item in body["items"]] == [TITLE]


def test_a_run_without_a_title_is_named_after_its_type(
    client: TestClient, db_session: Session, project: Project, job: Job
) -> None:
    job.type, job.title = "emotion_analysis", None
    db_session.commit()
    log_in(client, OWNER_EMAIL)

    body = client.get(job_url(project.id, job.id)).json()

    assert body["title"] == "Emotion analysis"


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


def jobs_url(project_id: int) -> str:
    return f"/api/projects/{project_id}/jobs"


def job_with_status(session: Session, access: ProjectAccess, status: str) -> Job:
    """Start a job and set its status, so a test can hold more than the active-job limit."""
    job = enqueue(session, access)
    job.status = status
    session.flush()
    return job


def test_jobs_are_listed_newest_first_with_their_requester(
    client: TestClient, db_session: Session, owner: User, project: Project, access: ProjectAccess
) -> None:
    newest_lowest_id, oldest, tied_low_id, tied_high_id = (
        job_with_status(db_session, access, "succeeded") for _ in range(4)
    )
    now = db_now(db_session)
    newest_lowest_id.created_at = now + timedelta(hours=1)
    oldest.created_at = now - timedelta(hours=1)
    db_session.flush()
    log_in(client, OWNER_EMAIL)

    body = client.get(jobs_url(project.id)).json()

    # created_at decides, not the id; the two jobs that share one are ordered by id.
    assert [item["id"] for item in body["items"]] == [
        newest_lowest_id.id,
        tied_high_id.id,
        tied_low_id.id,
        oldest.id,
    ]
    assert body["total"] == 4
    assert (body["page"], body["page_size"]) == (1, 20)
    assert body["items"][0]["requested_by"] == {"user_id": owner.id, "full_name": owner.full_name}


def test_the_list_is_paginated(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    jobs = [job_with_status(db_session, access, "succeeded") for _ in range(3)]
    log_in(client, OWNER_EMAIL)

    body = client.get(jobs_url(project.id), params={"page": 2, "page_size": 2}).json()

    assert [item["id"] for item in body["items"]] == [jobs[0].id]
    assert (body["total"], body["page"], body["page_size"]) == (3, 2, 2)


def test_the_status_filter_takes_several_values(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job_with_status(db_session, access, "failed")
    queued = job_with_status(db_session, access, "queued")
    running = job_with_status(db_session, access, "running")
    log_in(client, OWNER_EMAIL)

    body = client.get(jobs_url(project.id), params={"status": ["queued", "running"]}).json()

    assert [item["id"] for item in body["items"]] == [running.id, queued.id]
    assert body["total"] == 2


def test_an_unknown_status_is_rejected(client: TestClient, project: Project) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(jobs_url(project.id), params={"status": "paused"})

    assert response.status_code == 422


def test_the_list_leaves_out_other_projects_jobs(
    client: TestClient,
    db_session: Session,
    owner: User,
    project: Project,
    other_project: Project,
    job: Job,
) -> None:
    other_access = ProjectAccess(project_id=other_project.id, user=owner, role=ProjectRole.OWNER)
    job_with_status(db_session, other_access, "succeeded")
    log_in(client, OWNER_EMAIL)

    body = client.get(jobs_url(project.id)).json()

    assert [item["id"] for item in body["items"]] == [job.id]
    assert body["total"] == 1


def test_the_list_marks_stale_jobs_interrupted(
    client: TestClient, db_session: Session, project: Project, job: Job
) -> None:
    job.status = "running"
    job.heartbeat_at = db_now(db_session) - STALE_AFTER - timedelta(seconds=1)
    db_session.flush()
    log_in(client, OWNER_EMAIL)

    body = client.get(jobs_url(project.id)).json()

    assert body["items"][0]["status"] == "interrupted"


def test_a_non_member_cannot_list_the_jobs(
    client: TestClient, db_session: Session, project: Project, job: Job
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.get(jobs_url(project.id)).status_code == 403
