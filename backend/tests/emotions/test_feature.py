"""The emotions feature: hidden while off, refused while not set up, back with its data (#196)."""

from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.datasets.models import Dataset
from src.features.models import FeatureToggle
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.projects.models import Project
from tests.auth_helpers import OWNER_EMAIL, log_in
from tests.emotions.test_router import assert_nothing_queued, runs_url
from tests.emotions.test_scores_router import run_url


def test_while_off_its_endpoints_answer_404_and_its_runs_come_back_when_on(
    client: TestClient, db_session: Session, project: Project, camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    toggle = db_session.get_one(FeatureToggle, "emotions")
    toggle.enabled = False
    db_session.flush()

    off = client.get(run_url(project.id, camp_run.id, "authors"))

    assert (off.status_code, off.json()["code"]) == (404, "feature_disabled")
    toggle.enabled = True
    db_session.flush()
    assert client.get(run_url(project.id, camp_run.id, "authors")).status_code == 200


def test_before_its_models_are_set_up_a_run_is_refused_and_nothing_is_queued(
    client: TestClient,
    db_session: Session,
    redis_server: FakeServer,
    project: Project,
    dataset: Dataset,
) -> None:
    log_in(client, OWNER_EMAIL)
    db_session.get_one(FeatureToggle, "emotions").setup_version = None
    db_session.flush()

    response = client.post(runs_url(project.id), json={"dataset_id": dataset.id})

    assert (response.status_code, response.json()["code"]) == (409, "feature_not_ready")
    assert "not downloaded yet" in response.json()["message"]
    assert_nothing_queued(db_session, redis_server)


def test_after_a_model_revision_changes_old_results_stay_readable(
    client: TestClient, db_session: Session, project: Project, camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    db_session.get_one(FeatureToggle, "emotions").setup_version = "an-older-revision"
    db_session.flush()

    scores = client.get(run_url(project.id, camp_run.id, "authors"))
    download = client.get(f"/api/projects/{project.id}/jobs/{camp_run.id}/results?format=csv")

    assert (scores.status_code, download.status_code) == (200, 200)


def test_a_failed_run_of_a_feature_turned_off_cannot_be_resumed(
    client: TestClient, db_session: Session, project: Project, camp_run: Job
) -> None:
    camp_run.status = JobStatus.FAILED
    db_session.get_one(FeatureToggle, "emotions").enabled = False
    db_session.flush()
    log_in(client, OWNER_EMAIL)

    response = client.post(f"/api/projects/{project.id}/jobs/{camp_run.id}/resume")

    assert (response.status_code, response.json()["code"]) == (404, "feature_disabled")
    db_session.refresh(camp_run)
    assert camp_run.status == JobStatus.FAILED


def test_while_off_its_runs_cannot_be_downloaded_through_the_jobs_route(
    client: TestClient, db_session: Session, project: Project, camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    url = f"/api/projects/{project.id}/jobs/{camp_run.id}/results?format=csv"
    assert client.get(url).status_code == 200
    db_session.get_one(FeatureToggle, "emotions").enabled = False
    db_session.flush()

    response = client.get(url)

    assert (response.status_code, response.json()["code"]) == (404, "feature_disabled")
