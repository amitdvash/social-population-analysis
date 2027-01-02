import csv
import io
from pathlib import Path

import fakeredis
import pyarrow as pa
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from openpyxl import load_workbook
from pydantic import SecretStr, ValidationError
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.accounts.service import save_llm_key
from src.clients.llm.ollama import OllamaProvider
from src.clients.llm.registry import PROVIDERS
from src.config import LLMModel, settings
from src.datasets import service as datasets_service
from src.datasets.constants import DATASET_NAME_MAX_LENGTH
from src.datasets.models import Dataset
from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping
from src.jobs.constants import (
    JOB_TITLE_MAX_LENGTH,
    JOB_TITLE_SEPARATOR,
    JobQueue,
    JobStatus,
)
from src.jobs.models import Job
from src.jobs.service import create_job, run_directory
from src.projects import service as projects_service
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.questionnaires import service
from src.questionnaires.constants import MODULE, RESULT_SCHEMA
from src.questionnaires.types import Questionnaire
from src.shared.export import ExportFormat
from src.shared.result_store import ParquetResultStore
from src.shared.types import BatchResult, RunMetadata
from tests.auth_helpers import OWNER_EMAIL, log_in, make_user
from tests.jobs.helpers import queued_jobs
from tests.questionnaires.helpers import ITEM_IDS, PARAMS, FakeProvider, as_class

PROVENANCE = {
    "prompt_version": "v",
    "model_revision": "sha-1",
}
TRAITS = ["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism"]


@pytest.fixture(autouse=True)
def allowed_models(monkeypatch: pytest.MonkeyPatch, provider: FakeProvider) -> None:
    allowed = LLMModel(provider="fake", model="test-model", label="Test")
    monkeypatch.setattr(settings, "llm_models", [allowed])


def runs_url(project: Project) -> str:
    return f"/api/projects/{project.id}/questionnaire-runs"


def run_body(dataset: Dataset, **changes: object) -> dict[str, object]:
    return {**PARAMS.model_dump(), "dataset_id": dataset.id, **changes}


def saved_rows(author_id: str, **answers: int | str) -> list[dict[str, object]]:
    """An author's rows: every item is 3, except the scores or statuses given."""
    rows: list[dict[str, object]] = []
    for item_id in ITEM_IDS:
        answer = answers.get(item_id, 3)
        scored = isinstance(answer, int)
        rows.append(
            {
                "author_id": author_id,
                "item_id": item_id,
                "status": "answered" if scored else answer,
                "score": answer if scored else None,
                "post_ids": [],
                "provider": None if answer == "not_enough_data" else "fake",
                "model_reported": "test-model-0125",
            }
        )
    return rows


def add_run(
    session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    *authors: list[dict[str, object]],
    schema: pa.Schema = RESULT_SCHEMA,
) -> Job:
    """A succeeded run with one saved batch per author."""
    params = run_body(dataset)
    job = create_job(session, access, MODULE.name, params, title="A run")
    job.status = JobStatus.SUCCEEDED
    session.flush()
    metadata = RunMetadata(
        dataset_id="sample",
        batch_unit="AUTHOR",
        batch_size=1,
        authors_per_batch=1,
        processor_id=MODULE.processor_id,
        config={
            "params": params,
            "provenance": {
                **PROVENANCE,
                "questionnaire": service.load_questionnaire("big_five_demo").model_dump(
                    mode="json"
                ),
            },
        },
    )
    store = ParquetResultStore(run_directory(job.id), metadata)
    for index, rows in enumerate(authors):
        table = pa.Table.from_pylist(rows, schema=schema)
        store.save(BatchResult(index=index, table=table))
    return job


@pytest.fixture
def two_camps(db_session: Session, access: ProjectAccess, data_dir: object) -> Dataset:
    """The authors of ``finished_run``; a4 has no population."""
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", population="camp"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created"
        ),
    )
    authors = b"author_id,camp\na1,right\na2,left\na3,left\na4,\n"
    posts = b"id,author,body,created\np1,a1,Hello,1000000000\n"
    uploaded, _ = datasets_service.upload_dataset(
        db_session, access, "Two camps", io.BytesIO(authors), io.BytesIO(posts), mapping
    )
    return uploaded


@pytest.fixture
def finished_run(db_session: Session, access: ProjectAccess, two_camps: Dataset) -> Job:
    skipped: dict[str, int | str] = dict.fromkeys(ITEM_IDS, "not_enough_data")
    invalid: dict[str, int | str] = dict.fromkeys(ITEM_IDS, "invalid_response")
    na = "insufficient_evidence"
    return add_run(
        db_session,
        access,
        two_camps,
        # E02 and O02 are reverse items.
        saved_rows("a1", E01=5, E02=2, O01=na, O02=1),
        saved_rows("a3", **skipped),
        saved_rows("a2", E01=1, E02=4, O01=na, O02=na),
        saved_rows("a4", **invalid),
    )


def test_the_questionnaires_are_listed_without_their_scoring_key(
    client: TestClient, owner: object
) -> None:
    log_in(client, OWNER_EMAIL)

    [questionnaire] = client.get("/api/questionnaires").json()

    assert questionnaire["questionnaire_id"] == "big_five_demo"
    assert questionnaire["scale"]["1"] == "Very inaccurate"
    assert questionnaire["traits"] == TRAITS
    assert [item["item_id"] for item in questionnaire["items"]] == ITEM_IDS
    assert questionnaire["items"][0].keys() == {"item_id", "text"}


def test_the_models_say_whether_posts_are_sent_out(
    client: TestClient, owner: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    local = LLMModel(provider="ollama", model="llama3.1:8b", label="Local")
    monkeypatch.setattr(settings, "llm_models", [local])
    monkeypatch.setattr(OllamaProvider, "unavailable_reason", lambda *_: "Still downloading.")
    # With its only model downloading, the feature itself is not ready (test_feature.py).
    monkeypatch.setattr(service, "unready_reason", lambda: None)
    log_in(client, OWNER_EMAIL)

    assert client.get("/api/questionnaires/models").json() == [
        {
            "provider": "ollama",
            "provider_label": "Ollama",
            "model": "llama3.1:8b",
            "model_id": "ollama/llama3.1:8b",
            "label": "Local",
            "price": "free",
            "free_requests_per_day": None,
            "free_tokens_per_day": None,
            "sends_posts_out": False,
            "is_tested": True,
            "unavailable_code": "not_ready",
            "unavailable_reason": "Still downloading.",
        }
    ]


def test_outside_models_are_offered_only_for_the_allowed_providers_and_need_the_users_key(
    client: TestClient, owner: User, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "llm_models", [])
    monkeypatch.setattr(settings, "llm_providers", ["openrouter", "groq"])
    save_llm_key(db_session, owner, "groq", SecretStr("gsk-test-key-0123456789"), None)
    log_in(client, OWNER_EMAIL)

    models = client.get("/api/questionnaires/models").json()

    # Every default model; their names are in the registry's test.
    openrouter = PROVIDERS["openrouter"].recommended_models
    assert [(m["provider"], m["model_id"], m["price"], m["unavailable_code"]) for m in models] == [
        *(("openrouter", model.model_id, model.price, "missing_key") for model in openrouter),
        ("groq", "gpt-oss-120b", "free_up_to_daily_limit", None),
        ("groq", "gpt-oss-20b", "free_up_to_daily_limit", None),
    ]
    assert all(model["sends_posts_out"] for model in models)
    assert "Settings > LLM account" in models[0]["unavailable_reason"]
    free_days = {(m["price"], m["free_requests_per_day"], m["free_tokens_per_day"]) for m in models}
    assert free_days == {
        ("paid", None, None),
        ("free", 50, None),
        ("free_up_to_daily_limit", 100, 200_000),
    }

    monkeypatch.setattr(settings, "llm_providers", ["groq"])
    models = client.get("/api/questionnaires/models").json()
    assert {model["provider"] for model in models} == {"groq"}


@pytest.mark.usefixtures("redis_server")
def test_a_run_on_an_outside_model_needs_the_provider_allowed_and_the_users_key(
    client: TestClient,
    owner: User,
    db_session: Session,
    project: Project,
    dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log_in(client, OWNER_EMAIL)
    body = run_body(dataset, provider="groq", model="openai/gpt-oss-20b")

    refused = client.post(runs_url(project), json=body)
    monkeypatch.setattr(settings, "llm_providers", ["groq"])
    without_key = client.post(runs_url(project), json=body)
    save_llm_key(db_session, owner, "groq", SecretStr("gsk-test-key-0123456789"), None)
    started = client.post(runs_url(project), json=body)

    assert (refused.status_code, refused.json()["code"]) == (422, "llm_model_not_allowed")
    assert (without_key.status_code, without_key.json()["code"]) == (409, "llm_key_missing")
    assert started.status_code == 201
    assert "gsk-test-key" not in started.text


def test_the_run_limits_are_those_a_run_is_checked_against(
    client: TestClient, project: Project, dataset: Dataset, redis_server: fakeredis.FakeServer
) -> None:
    log_in(client, OWNER_EMAIL)

    limits = client.get("/api/questionnaires/run-limits").json()

    most = limits["max_posts_per_author"]
    assert limits["default_posts_per_author"] == 20
    assert limits["default_min_words"] == 30
    words = limits["max_min_words"]
    for changes, status in (
        ({"posts_per_author": most, "min_words": words}, 201),
        ({"posts_per_author": most + 1}, 422),
        ({"min_words": words + 1}, 422),
    ):
        body = run_body(dataset, **changes)
        assert client.post(runs_url(project), json=body).status_code == status


@pytest.mark.parametrize(
    "path",
    ["/api/questionnaires", "/api/questionnaires/models", "/api/questionnaires/run-limits"],
)
def test_the_lists_need_a_login(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401


def test_a_member_starts_a_run(
    client: TestClient, project: Project, dataset: Dataset, redis_server: fakeredis.FakeServer
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(project), json=run_body(dataset) | {"model_label": "Forged"})

    assert response.status_code == 201
    job = response.json()
    assert (job["type"], job["status"]) == ("questionnaire", "queued")
    # The name to show is the server's, whatever the request says.
    assert job["params"] == run_body(dataset) | {"model_label": "Test"}
    assert job["title"] == "Big Five – Development Demo · Pilot tweets"
    [queued] = queued_jobs(redis_server, JobQueue.LIGHT)
    assert queued.args == (job["id"], 1)


@pytest.mark.usefixtures("redis_server")
def test_a_run_that_names_no_minimum_of_words_requires_the_default(
    client: TestClient, project: Project, dataset: Dataset
) -> None:
    log_in(client, OWNER_EMAIL)
    body = run_body(dataset)
    del body["min_words"]

    response = client.post(runs_url(project), json=body)

    assert response.json()["params"]["min_words"] == 30


@pytest.mark.usefixtures("redis_server")
def test_a_run_starts_with_the_longest_title_a_definition_and_a_dataset_allow(
    client: TestClient,
    db_session: Session,
    project: Project,
    dataset: Dataset,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    longest = JOB_TITLE_MAX_LENGTH - len(JOB_TITLE_SEPARATOR) - DATASET_NAME_MAX_LENGTH
    definition = service.load_questionnaire(PARAMS.questionnaire_id).model_dump()
    questionnaire = Questionnaire.model_validate({**definition, "title": "q" * longest})
    monkeypatch.setattr(service, "load_questionnaire", lambda _: questionnaire)
    dataset.name = "d" * DATASET_NAME_MAX_LENGTH
    db_session.commit()
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(project), json=run_body(dataset))

    assert response.status_code == 201
    assert len(response.json()["title"]) == JOB_TITLE_MAX_LENGTH
    with pytest.raises(ValidationError):
        Questionnaire.model_validate({**definition, "title": "q" * (longest + 1)})


@pytest.mark.parametrize(
    ("changes", "status", "code"),
    [
        ({"model": "other"}, 422, "llm_model_not_allowed"),
        ({"questionnaire_id": "missing"}, 404, "questionnaire_not_found"),
        ({"dataset_id": 999_999}, 404, "dataset_not_found"),
        ({"posts_per_author": 0}, 422, "validation_error"),
        ({"min_words": 0}, 422, "validation_error"),
        ({"unknown": 1}, 422, "validation_error"),
    ],
)
def test_an_invalid_run_is_not_created(
    client: TestClient,
    project: Project,
    dataset: Dataset,
    changes: dict[str, object],
    status: int,
    code: str,
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(project), json=run_body(dataset, **changes))

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert client.get(runs_url(project)).json()["total"] == 0


def test_a_run_on_a_model_that_is_not_ready_is_not_created(
    client: TestClient,
    project: Project,
    dataset: Dataset,
    provider: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Another model is ready, so the feature is: only this model refuses.
    monkeypatch.setitem(PROVIDERS, "ready", as_class(FakeProvider()))
    monkeypatch.setattr(
        settings,
        "llm_models",
        [*settings.llm_models, LLMModel(provider="ready", model="m", label="M")],
    )
    provider.unavailable = "Still downloading."
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(project), json=run_body(dataset))

    assert (response.status_code, response.json()["code"]) == (503, "llm_model_unavailable")
    assert "Still downloading." in response.json()["message"]
    assert client.get(runs_url(project)).json()["total"] == 0


def test_a_dataset_of_another_project_is_not_found(
    client: TestClient, db_session: Session, access: ProjectAccess, dataset: Dataset
) -> None:
    other = projects_service.create_project(db_session, access.user, "Other")
    log_in(client, OWNER_EMAIL)

    response = client.post(runs_url(other), json=run_body(dataset))

    assert (response.status_code, response.json()["code"]) == (404, "dataset_not_found")


def test_only_questionnaire_runs_are_listed(
    client: TestClient, db_session: Session, access: ProjectAccess, project: Project
) -> None:
    run = create_job(db_session, access, MODULE.name, {}, title="A run")
    create_job(db_session, access, "other", {}, title="A run")
    log_in(client, OWNER_EMAIL)

    body = client.get(runs_url(project)).json()

    assert ([job["id"] for job in body["items"]], body["total"]) == ([run.id], 1)


def test_the_summary_scores_traits_and_counts_answers(
    client: TestClient, project: Project, two_camps: Dataset, finished_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    body = client.get(f"{runs_url(project)}/{finished_run.id}/summary").json()

    assert (body["job_id"], body["provenance"]) == (finished_run.id, PROVENANCE)
    assert body["params"] == run_body(two_camps)
    assert body["authors_total"] == 4
    assert body["authors_by_outcome"] == {
        "scored": 2,
        "insufficient_evidence": 0,
        "not_enough_data": 1,
        "invalid_response": 1,
        "posts_too_long": 0,
        "timed_out": 0,
        "posts_refused": 0,
    }
    traits = {trait["name"]: trait for trait in body["traits"]}
    assert list(traits) == TRAITS
    # a1 is (5 + 4) / 2 and a2 is (1 + 2) / 2, after reversing E02.
    assert traits["extraversion"] == {
        "name": "extraversion",
        "authors": 2,
        "mean": 3.0,
        "std": pytest.approx(4.5**0.5),
    }
    # Only a1 answered at least half of the items, with a reversed 1.
    assert traits["openness"] == {"name": "openness", "authors": 1, "mean": 5.0, "std": None}
    items = {item["item_id"]: item["counts"] for item in body["items"]}
    assert items["E02"] == {
        "1": 0,
        "2": 1,
        "3": 0,
        "4": 1,
        "5": 0,
        "insufficient_evidence": 0,
        "not_enough_data": 1,
        "invalid_response": 1,
        "posts_too_long": 0,
        "timed_out": 0,
        "posts_refused": 0,
    }


def test_a_run_from_before_the_provider_was_saved_still_opens(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    two_camps: Dataset,
) -> None:
    # The schema of module version 1.
    old_schema = pa.schema([RESULT_SCHEMA.field(index) for index in range(5)])
    assert old_schema.names == ["author_id", "item_id", "status", "score", "post_ids"]
    rows = [saved_rows("a1"), saved_rows("a2", E01=1)]
    old = add_run(db_session, access, two_camps, *rows, schema=old_schema)
    new = add_run(db_session, access, two_camps, *rows)
    log_in(client, OWNER_EMAIL)

    def read(run: Job, view: str) -> Response:
        response = client.get(f"{runs_url(project)}/{run.id}/{view}")
        assert response.status_code == 200, response.text
        return response

    old_summary, new_summary = (read(run, "summary").json() for run in (old, new))
    assert old_summary.pop("models_reported") == []
    assert new_summary.pop("models_reported") == ["test-model-0125"]
    assert (old_summary.pop("providers"), new_summary.pop("providers")) == ([], ["Fake"])
    assert {**old_summary, "job_id": new.id} == new_summary
    assert read(old, "authors").content == read(new, "authors").content
    old_scores, new_scores = (read(run, "scores?format=csv").text for run in (old, new))
    assert old_scores == new_scores.replace('"Fake"', "")
    about = load_workbook(io.BytesIO(read(old, "scores?format=xlsx").content))["About"]
    assert "Not recorded" in dict(about.iter_rows(values_only=True))["Providers"]
    results = f"/api/projects/{project.id}/jobs/{old.id}/results"
    header = client.get(f"{results}?format=csv").text.splitlines()[0]
    assert header == '"author_id","item_id","status","score","post_ids","population"'
    assert client.get(f"{results}?format=xlsx").status_code == 200


def test_the_summary_compares_populations(
    client: TestClient, project: Project, finished_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    body = client.get(f"{runs_url(project)}/{finished_run.id}/summary").json()

    left, right, without = body["populations"]
    assert [group["name"] for group in body["populations"]] == ["left", "right", None]
    assert (left["authors_total"], right["authors_total"], without["authors_total"]) == (2, 1, 1)
    assert left["authors_by_outcome"] == {
        "scored": 1,
        "insufficient_evidence": 0,
        "not_enough_data": 1,
        "invalid_response": 0,
        "posts_too_long": 0,
        "timed_out": 0,
        "posts_refused": 0,
    }
    assert [trait["name"] for trait in left["traits"]] == TRAITS
    # a2 is the only scored author of left, and a1 of right.
    extraversion = TRAITS.index("extraversion")
    assert left["traits"][extraversion] == {
        "name": "extraversion",
        "authors": 1,
        "mean": 1.5,
        "std": None,
    }
    assert right["traits"][extraversion]["mean"] == 4.5
    assert without["traits"][extraversion]["authors"] == 0
    [left_counts] = [item["counts"] for item in left["items"] if item["item_id"] == "E02"]
    assert {answer: count for answer, count in left_counts.items() if count} == {
        "4": 1,
        "not_enough_data": 1,
    }


def test_a_dataset_without_populations_has_none_to_compare(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
) -> None:
    run = add_run(db_session, access, dataset, saved_rows("a1"))
    log_in(client, OWNER_EMAIL)

    body = client.get(f"{runs_url(project)}/{run.id}/summary").json()

    assert (body["authors_total"], body["populations"]) == (1, [])


def test_an_author_of_a_dataset_without_populations_has_none_in_the_table_and_files(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
) -> None:
    run = add_run(db_session, access, dataset, saved_rows("a1"))
    log_in(client, OWNER_EMAIL)
    url = f"{runs_url(project)}/{run.id}"

    (author,) = client.get(f"{url}/authors").json()["items"]
    (row,) = csv.DictReader(io.StringIO(client.get(f"{url}/scores?format=csv").text))
    excel_file = client.get(f"{url}/scores?format=xlsx")
    sheet = load_workbook(io.BytesIO(excel_file.content))["Results"]

    assert author["population"] is None
    assert row["population"] == ""
    assert (sheet["B1"].value, sheet["B2"].value) == ("population", None)


def test_the_scores_download_as_csv_with_one_row_per_author(
    client: TestClient, project: Project, finished_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(f"{runs_url(project)}/{finished_run.id}/scores?format=csv")

    filename = f"job-{finished_run.id}-questionnaire-scores.csv"
    assert response.headers["content-disposition"] == f'attachment; filename="{filename}"'
    assert list(csv.reader(io.StringIO(response.text))) == [
        ["author_id", "population", "outcome", "provider", *TRAITS],
        ["a1", "right", "scored", "Fake", "5", "3", "4.5", "3", "3"],
        ["a2", "left", "scored", "Fake", "", "3", "1.5", "3", "3"],
        ["a3", "left", "not_enough_data", "", "", "", "", "", ""],
        ["a4", "", "invalid_response", "Fake", "", "", "", "", ""],
    ]


def test_the_scores_download_as_excel_with_what_they_mean(
    client: TestClient, project: Project, finished_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(f"{runs_url(project)}/{finished_run.id}/scores?format=xlsx")

    assert response.headers["content-type"] == ExportFormat.XLSX.media_type
    workbook = load_workbook(io.BytesIO(response.content))
    rows = list(workbook["Results"].iter_rows(values_only=True))
    assert rows[0] == ("author_id", "population", "outcome", "provider", *TRAITS)
    assert rows[1] == ("a1", "right", "scored", "Fake", 5, 3, 4.5, 3, 3)
    assert len(rows) == 5
    about = dict(workbook["About"].iter_rows(values_only=True))
    assert about["Job id"] == str(finished_run.id)
    assert "not a diagnosis" in about["Note"]
    assert "from 1 to 5" in about["Scores"]


def test_a_run_that_changed_provider_shows_every_one_that_answered(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    two_camps: Dataset,
) -> None:
    by_groq = [{**row, "provider": "groq"} for row in saved_rows("a1")]
    by_openrouter = [{**row, "provider": "openrouter"} for row in saved_rows("a2")]
    not_sent = saved_rows("a3", **dict.fromkeys(ITEM_IDS, "not_enough_data"))
    run = add_run(db_session, access, two_camps, by_openrouter, by_groq, not_sent)
    log_in(client, OWNER_EMAIL)
    url = f"{runs_url(project)}/{run.id}"

    summary = client.get(f"{url}/summary").json()
    rows = csv.DictReader(io.StringIO(client.get(f"{url}/scores?format=csv").text))
    workbook = load_workbook(io.BytesIO(client.get(f"{url}/scores?format=xlsx").content))

    assert summary["providers"] == ["Groq", "OpenRouter"]
    assert {row["author_id"]: row["provider"] for row in rows} == {
        "a1": "Groq",
        "a2": "OpenRouter",
        "a3": "",
    }
    about = dict(workbook["About"].iter_rows(values_only=True))
    assert about["Providers"].startswith("Groq, OpenRouter.")


def test_the_api_csv_and_excel_hold_the_same_authors(
    client: TestClient, project: Project, finished_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    url = f"{runs_url(project)}/{finished_run.id}"

    authors = client.get(f"{url}/authors").json()["items"]
    csv_file = client.get(f"{url}/scores?format=csv")
    excel_file = client.get(f"{url}/scores?format=xlsx")

    expected = [
        (a["author_id"], a["population"], a["outcome"], *(a["scores"][t] for t in TRAITS))
        for a in authors
    ]
    csv_rows = [
        (author_id, population or None, outcome, *(float(s) if s else None for s in scores))
        for author_id, population, outcome, _provider, *scores in csv.reader(
            io.StringIO(csv_file.text)
        )
        if author_id != "author_id"
    ]
    sheet = load_workbook(io.BytesIO(excel_file.content))["Results"]
    assert len(expected) == 4
    assert csv_rows == expected
    excel_rows = [
        (author_id, population, outcome, *scores)
        for author_id, population, outcome, _provider, *scores in sheet.iter_rows(
            min_row=2, values_only=True
        )
    ]
    assert excel_rows == expected


def test_authors_are_paged_by_id_with_their_scores(
    client: TestClient, project: Project, finished_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    url = f"{runs_url(project)}/{finished_run.id}/authors"

    first = client.get(url, params={"page_size": 3}).json()
    second = client.get(url, params={"page_size": 3, "page": 2}).json()

    assert (first["total"], second["total"]) == (4, 4)
    assert [(author["author_id"], author["outcome"]) for author in first["items"]] == [
        ("a1", "scored"),
        ("a2", "scored"),
        ("a3", "not_enough_data"),
    ]
    assert [author["population"] for author in first["items"]] == ["right", "left", "left"]
    assert first["items"][1]["scores"] == {
        "openness": None,
        "conscientiousness": 3.0,
        "extraversion": 1.5,
        "agreeableness": 3.0,
        "neuroticism": 3.0,
    }
    assert [author["author_id"] for author in second["items"]] == ["a4"]
    assert set(second["items"][0]["scores"].values()) == {None}


@pytest.mark.parametrize("view", ["summary", "authors", "scores?format=csv"])
def test_a_run_that_has_not_succeeded_has_no_results(
    client: TestClient, db_session: Session, access: ProjectAccess, project: Project, view: str
) -> None:
    job = create_job(db_session, access, MODULE.name, {}, title="A run")
    log_in(client, OWNER_EMAIL)

    response = client.get(f"{runs_url(project)}/{job.id}/{view}")

    assert (response.status_code, response.json()["code"]) == (409, "job_not_succeeded")


def test_a_job_of_another_type_is_not_found(
    client: TestClient, db_session: Session, access: ProjectAccess, project: Project
) -> None:
    job = create_job(db_session, access, "other", {}, title="A run")
    log_in(client, OWNER_EMAIL)

    response = client.get(f"{runs_url(project)}/{job.id}/summary")

    assert (response.status_code, response.json()["code"]) == (404, "job_not_found")


def test_a_run_is_scored_with_the_questionnaire_it_started_with(
    client: TestClient, project: Project, finished_run: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_in(client, OWNER_EMAIL)
    url = f"{runs_url(project)}/{finished_run.id}/summary"
    before = client.get(url).json()
    monkeypatch.setattr(service, "DEFINITIONS_DIR", settings.data_dir)

    assert client.get(url).json() == before
    assert before["questionnaire"]["title"] == "Big Five – Development Demo"
    assert before["questionnaire"]["items"][0].keys() == {"item_id", "text"}


def test_an_author_without_a_single_answer_is_not_scored(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
) -> None:
    nothing: dict[str, int | str] = dict.fromkeys(ITEM_IDS, "insufficient_evidence")
    run = add_run(
        db_session,
        access,
        dataset,
        saved_rows("a1", **nothing),
        saved_rows("a2", **{**nothing, "O01": 4}),
    )
    log_in(client, OWNER_EMAIL)

    body = client.get(f"{runs_url(project)}/{run.id}/summary").json()

    assert body["authors_by_outcome"]["scored"] == 1
    assert body["authors_by_outcome"]["insufficient_evidence"] == 1


@pytest.mark.parametrize("path", ["", "/1/summary", "/1/authors", "/1/scores?format=csv"])
def test_a_non_member_is_refused(
    client: TestClient, db_session: Session, project: Project, path: str
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.get(runs_url(project) + path).status_code == 403


def test_a_non_member_cannot_start_a_run(
    client: TestClient, db_session: Session, project: Project, dataset: Dataset
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.post(runs_url(project), json=run_body(dataset)).status_code == 403


def own_parameters(client: TestClient, job: Job) -> dict[str, str]:
    response = client.get(f"/api/projects/{job.project_id}/jobs/{job.id}")
    assert response.status_code == 200
    return {row["label"]: row["value"] for row in response.json()["own_parameters"]}


def queue_run(
    session: Session, access: ProjectAccess, without: tuple[str, ...] = (), **changes: object
) -> Job:
    """A queued run with these params as stored, whatever start_run would accept now."""
    stored = PARAMS.model_dump(mode="json") | {"model_label": "GLM 5.3"} | changes
    params = {name: value for name, value in stored.items() if name not in without}
    return create_job(session, access, MODULE.name, params, title="A run")


def test_the_run_page_gets_a_queued_runs_parameters_in_words_and_in_order(
    client: TestClient, db_session: Session, access: ProjectAccess
) -> None:
    job = queue_run(db_session, access, provider="openrouter", posts_per_author=80, min_words=30)
    log_in(client, OWNER_EMAIL)

    assert list(own_parameters(client, job).items()) == [
        ("Questionnaire", "Big Five – Development Demo"),
        ("Model", "GLM 5.3 on OpenRouter"),
        ("Posts per author", "Up to 80"),
        ("Minimum words per author", "30"),
    ]


def test_an_old_run_shows_the_minimum_words_it_used_and_its_models_listed_name(
    client: TestClient, db_session: Session, access: ProjectAccess
) -> None:
    # More posts than a run may ask for today.
    job = queue_run(db_session, access, without=("min_words", "model_label"), posts_per_author=200)
    log_in(client, OWNER_EMAIL)

    parameters = own_parameters(client, job)

    assert parameters["Minimum words per author"] == "100"
    assert parameters["Model"] == "Test on Fake"
    assert parameters["Posts per author"] == "Up to 200"


def test_a_run_on_a_provider_that_is_gone_shows_the_names_it_stored(
    client: TestClient, db_session: Session, access: ProjectAccess
) -> None:
    job = queue_run(db_session, access, without=("model_label",), provider="gone", model="m-1")
    log_in(client, OWNER_EMAIL)

    assert own_parameters(client, job)["Model"] == "m-1 on gone"


def test_a_run_whose_questionnaire_is_gone_shows_the_title_it_recorded_or_else_the_id(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    finished_run: Job,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    finished_run.started_at = finished_run.created_at
    queued = queue_run(db_session, access)
    monkeypatch.setattr(service, "DEFINITIONS_DIR", tmp_path)
    log_in(client, OWNER_EMAIL)

    assert own_parameters(client, finished_run)["Questionnaire"] == "Big Five – Development Demo"
    assert own_parameters(client, queued)["Questionnaire"] == "big_five_demo"


def test_a_run_with_an_invalid_metadata_json_still_opens(
    client: TestClient, db_session: Session, finished_run: Job
) -> None:
    finished_run.started_at = finished_run.created_at
    (run_directory(finished_run.id) / "metadata.json").write_text('{"dataset_id": ')
    log_in(client, OWNER_EMAIL)

    assert own_parameters(client, finished_run)["Questionnaire"] == "Big Five – Development Demo"
