"""Choosing what a run resumes with, among what its job type lists (#241)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.clients.llm.exceptions import LLMKeyMissingError, LLMModelUnavailableError
from src.clients.llm.types import ModelPrice
from src.config import settings
from src.exceptions import AppError
from src.jobs import runner, service
from src.jobs.constants import JobStatus
from src.jobs.exceptions import (
    JobNotResumableError,
    ResumeModelNotAllowedError,
    ResumeProviderGoneError,
)
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.jobs.types import LLMChoice, ResumeOption
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.jobs import handlers
from tests.jobs.helpers import PARAMS, TITLE, enqueue, set_state

pytestmark = pytest.mark.usefixtures("job_types", "redis_server", "task_sessions")

FIRST = LLMChoice(provider="groq", model="small")
SECOND = LLMChoice(provider="openrouter", model="vendor/small")


def option(llm: LLMChoice, **changes: object) -> ResumeOption:
    fields: dict[str, object] = {
        **llm.model_dump(),
        "provider_label": llm.provider.capitalize(),
        "label": "Small",
        "price": ModelPrice.FREE,
        "sends_posts_out": True,
        "needs_own_key": True,
        "unavailable_code": None,
        "unavailable_reason": None,
        "is_current": False,
        **changes,
    }
    return ResumeOption.model_validate(fields)


@pytest.fixture(autouse=True)
def allowed_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_providers", [FIRST.provider, SECOND.provider])


@pytest.fixture
def stopped(db_session: Session, access: ProjectAccess) -> Job:
    """A stopped run that asked FIRST, and may resume with FIRST or SECOND."""
    handlers.options = [option(FIRST), option(SECOND)]
    job = runner.enqueue(db_session, access, "with_options", PARAMS, title=TITLE, llm=FIRST)
    return set_state(db_session, job, JobStatus.STOPPED)


def llms_of(session: Session, job: Job) -> list[tuple[str | None, str | None]]:
    attempts = service.list_attempts(session, job.id)
    return [(timed.attempt.llm_provider, timed.attempt.llm_model) for timed in attempts]


@pytest.mark.parametrize(("choice", "used"), [(None, FIRST), (SECOND, SECOND)])
def test_a_resume_uses_the_choice_or_else_what_the_last_attempt_used(
    db_session: Session,
    access: ProjectAccess,
    stopped: Job,
    choice: LLMChoice | None,
    used: LLMChoice,
) -> None:
    params = dict(stopped.params)

    runner.resume(db_session, access, stopped.id, choice)
    run_job(stopped.id, 2)

    assert llms_of(db_session, stopped) == [("groq", "small"), (used.provider, used.model)]
    [context] = handlers.received
    assert context.llm == used
    db_session.refresh(stopped)
    assert stopped.params == params


def test_a_second_resume_without_a_choice_stays_with_the_provider_chosen_before(
    db_session: Session, access: ProjectAccess, stopped: Job
) -> None:
    runner.resume(db_session, access, stopped.id, SECOND)
    set_state(db_session, stopped, JobStatus.STOPPED)

    runner.resume(db_session, access, stopped.id)

    assert llms_of(db_session, stopped)[2] == ("openrouter", "vendor/small")


MISSING_KEY = {"unavailable_code": "missing_key", "unavailable_reason": "No key."}
NOT_READY = {"unavailable_code": "not_ready", "unavailable_reason": "Still downloading."}


@pytest.mark.parametrize(
    ("options", "choice", "error"),
    [
        ([option(FIRST)], SECOND, ResumeModelNotAllowedError),
        ([option(SECOND)], None, ResumeProviderGoneError),
        ([], None, ResumeProviderGoneError),
        ([option(FIRST, **MISSING_KEY)], None, LLMKeyMissingError),
        ([option(FIRST), option(SECOND, **MISSING_KEY)], SECOND, LLMKeyMissingError),
        ([option(FIRST, **NOT_READY)], None, LLMModelUnavailableError),
    ],
)
def test_a_resume_that_could_not_run_is_refused_and_changes_nothing(
    db_session: Session,
    access: ProjectAccess,
    stopped: Job,
    options: list[ResumeOption],
    choice: LLMChoice | None,
    error: type[AppError],
) -> None:
    handlers.options = options

    with pytest.raises(error):
        runner.resume(db_session, access, stopped.id, choice)

    db_session.rollback()
    db_session.refresh(stopped)
    assert (stopped.status, stopped.attempt) == (JobStatus.STOPPED, 1)


def test_a_job_that_cannot_resume_says_so_before_anything_about_its_provider(
    db_session: Session, access: ProjectAccess, stopped: Job
) -> None:
    handlers.options = [option(FIRST, **MISSING_KEY)]
    set_state(db_session, stopped, JobStatus.SUCCEEDED)

    with pytest.raises(JobNotResumableError):
        runner.resume(db_session, access, stopped.id)


def jobs_url(project: Project, job: Job) -> str:
    return f"/api/projects/{project.id}/jobs/{job.id}"


def test_a_member_chooses_the_provider_through_the_endpoints(
    client: TestClient, project: Project, stopped: Job
) -> None:
    log_in(client, "owner@lab.example")
    url = jobs_url(project, stopped)

    options = client.get(f"{url}/resume-options")
    refused = client.post(f"{url}/resume", json={"provider": "groq", "model": "large"})
    resumed = client.post(f"{url}/resume", json=SECOND.model_dump())
    attempts = client.get(url).json()["attempts"]

    assert options.status_code == 200
    assert [(item["provider"], item["is_current"]) for item in options.json()] == [
        ("groq", True),
        ("openrouter", False),
    ]
    assert (refused.status_code, refused.json()["code"]) == (409, "resume_model_not_allowed")
    assert "new run" in refused.json()["message"]
    assert (resumed.status_code, resumed.json()["status"]) == (200, "queued")
    assert [attempt["provider_label"] for attempt in attempts] == ["Groq", "OpenRouter"]


def test_a_job_type_without_options_resumes_as_before_and_takes_no_choice(
    client: TestClient, db_session: Session, project: Project, access: ProjectAccess
) -> None:
    job = set_state(db_session, enqueue(db_session, access), JobStatus.STOPPED)
    log_in(client, "owner@lab.example")
    url = jobs_url(project, job)

    options = client.get(f"{url}/resume-options")
    refused = client.post(f"{url}/resume", json=FIRST.model_dump())
    resumed = client.post(f"{url}/resume")

    assert (options.status_code, options.json()) == (200, [])
    assert (refused.status_code, refused.json()["code"]) == (422, "resume_choice_not_supported")
    assert resumed.status_code == 200
    assert client.get(url).json()["attempts"][1]["provider_label"] is None


def test_a_non_member_cannot_see_the_options(
    client: TestClient, db_session: Session, project: Project, stopped: Job
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.get(f"{jobs_url(project, stopped)}/resume-options").status_code == 403
