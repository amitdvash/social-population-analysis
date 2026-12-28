"""The questionnaires feature: off hides it, and no usable model makes it not ready (#196)."""

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.clients.llm.registry import PROVIDERS
from src.config import LLMModel, settings
from src.datasets.models import Dataset
from src.features import status
from src.features.constants import FeatureStatus
from src.features.models import FeatureToggle
from src.jobs.constants import JobQueue, JobStatus
from src.jobs.models import Job
from src.jobs.service import create_job
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.questionnaires.constants import MODULE
from tests.auth_helpers import OWNER_EMAIL, log_in
from tests.jobs.helpers import queued_jobs
from tests.questionnaires.helpers import PARAMS, FakeProvider, as_class

pytestmark = pytest.mark.usefixtures("redis_server")

URLS = ["/api/questionnaires", "/api/questionnaires/models", "/api/questionnaires/run-limits"]


@pytest.fixture(autouse=True)
def allowed_models(monkeypatch: pytest.MonkeyPatch, provider: FakeProvider) -> None:
    monkeypatch.setattr(
        settings, "llm_models", [LLMModel(provider="fake", model="test-model", label="Test")]
    )


def turn_off(session: Session) -> None:
    session.get_one(FeatureToggle, "questionnaires").enabled = False
    session.flush()


def test_while_off_every_endpoint_answers_404_and_nothing_is_queued(
    client: TestClient,
    db_session: Session,
    redis_server: FakeServer,
    project: Project,
    dataset: Dataset,
) -> None:
    log_in(client, OWNER_EMAIL)
    turn_off(db_session)
    runs = f"/api/projects/{project.id}/questionnaire-runs"

    responses = [client.get(url) for url in [*URLS, runs]]
    started = client.post(runs, json={**PARAMS.model_dump(), "dataset_id": dataset.id})

    for response in [*responses, started]:
        assert (response.status_code, response.json()["code"]) == (404, "feature_disabled")
    assert queued_jobs(redis_server, JobQueue.LIGHT) == []


def test_while_off_a_run_can_be_neither_resumed_nor_downloaded(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
) -> None:
    job = create_job(
        db_session,
        access,
        MODULE.name,
        {**PARAMS.model_dump(), "dataset_id": dataset.id},
        title="A run",
    )
    job.status = JobStatus.FAILED
    turn_off(db_session)
    log_in(client, OWNER_EMAIL)
    base = f"/api/projects/{project.id}/jobs/{job.id}"

    resumed = client.post(f"{base}/resume")
    downloaded = client.get(f"{base}/results?format=csv")

    assert (resumed.status_code, resumed.json()["code"]) == (404, "feature_disabled")
    assert (downloaded.status_code, downloaded.json()["code"]) == (404, "feature_disabled")


def test_without_a_model_that_can_answer_its_runs_stay_readable_but_none_resumes(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
    provider: FakeProvider,
) -> None:
    job = create_job(
        db_session,
        access,
        MODULE.name,
        {**PARAMS.model_dump(), "dataset_id": dataset.id},
        title="A run",
    )
    job.status = JobStatus.FAILED
    db_session.flush()
    provider.unavailable = "Still downloading."
    log_in(client, OWNER_EMAIL)

    state = status.get_state(db_session, "questionnaires")
    listed = client.get(f"/api/projects/{project.id}/questionnaire-runs")
    resumed = client.post(f"/api/projects/{project.id}/jobs/{job.id}/resume")

    assert state.status is FeatureStatus.NEEDS_SETUP
    assert state.reason == "No language model can answer yet. Test: Still downloading."
    assert listed.status_code == 200
    assert [run["id"] for run in listed.json()["items"]] == [job.id]
    assert (resumed.status_code, resumed.json()["code"]) == (409, "feature_not_ready")
    assert "Still downloading." in resumed.json()["message"]


def test_with_no_model_configured_it_needs_setup(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "llm_models", [])

    state = status.get_state(db_session, "questionnaires")

    assert (state.status, state.reason) == (
        FeatureStatus.NEEDS_SETUP,
        "No language model is configured: set LLM_MODELS or LLM_PROVIDERS for the server.",
    )


def test_one_model_that_can_answer_makes_it_ready(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, provider: FakeProvider
) -> None:
    unready = FakeProvider()
    unready.unavailable = "Still downloading."
    monkeypatch.setitem(PROVIDERS, "slow", as_class(unready))
    monkeypatch.setattr(
        settings,
        "llm_models",
        [LLMModel(provider="slow", model="a", label="A"), *settings.llm_models],
    )

    assert status.get_state(db_session, "questionnaires").status is FeatureStatus.READY


def test_an_outside_provider_alone_makes_it_ready_whatever_keys_users_saved(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "llm_models", [])
    monkeypatch.setattr(settings, "llm_providers", ["groq"])

    assert status.get_state(db_session, "questionnaires").status is FeatureStatus.READY


def running_run(session: Session, access: ProjectAccess, dataset: Dataset) -> Job:
    job = create_job(
        session,
        access,
        MODULE.name,
        {**PARAMS.model_dump(), "dataset_id": dataset.id},
        title="A run",
    )
    job.status = JobStatus.RUNNING
    session.flush()
    return job


def test_without_a_model_that_can_answer_a_run_can_be_stopped_but_not_resumed(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
    provider: FakeProvider,
) -> None:
    job = running_run(db_session, access, dataset)
    provider.unavailable = "Still downloading."
    log_in(client, OWNER_EMAIL)
    base = f"/api/projects/{project.id}/jobs/{job.id}"

    stopped = client.post(f"{base}/stop")
    resumed = client.post(f"{base}/resume")

    assert (stopped.status_code, stopped.json()["status"]) == (200, "stopped")
    assert (resumed.status_code, resumed.json()["code"]) == (409, "feature_not_ready")
    assert "Still downloading." in resumed.json()["message"]


@pytest.mark.parametrize(("action", "status"), [("stop", "stopped"), ("cancel", "cancelled")])
def test_while_off_a_run_can_still_be_stopped_or_cancelled(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
    action: str,
    status: str,
) -> None:
    job = running_run(db_session, access, dataset)
    turn_off(db_session)
    log_in(client, OWNER_EMAIL)

    response = client.post(f"/api/projects/{project.id}/jobs/{job.id}/{action}")

    assert (response.status_code, response.json()["status"]) == (200, status)
