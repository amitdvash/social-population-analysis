"""Downloading a finished run's results, from real runs of the test modules (#121)."""

import csv
import io
import json
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from src.config import settings
from src.datasets import service as datasets_service
from src.datasets.models import Dataset
from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping
from src.jobs import service
from src.jobs.constants import JobStatus
from src.jobs.exceptions import JobNotFoundError, JobNotSucceededError
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.shared import export
from src.shared.export import ExportFormat
from src.shared.result_store import StoredResults, read_run_metadata
from tests.auth_helpers import log_in, make_user
from tests.jobs.analysis_example import AUTHOR_MODULE, MODULE
from tests.jobs.helpers import run_module
from tests.projects.helpers import add_to_project

pytestmark = pytest.mark.usefixtures("redis_server", "example_modules")

OWNER_EMAIL = "owner@lab.example"
MISSING_JOB_ID = 999_999
AUTHORS_CSV = b"author_id,camp\na1,left\na2,right\na3,\n"
POSTS_CSV = (
    b"id,author,body,created\n"
    b"p1,a2,Hello,1000000000\n"
    b"p2,a1,Four,1000000100\n"
    b"p3,a3,Good day,1000000200\n"
    b"p4,a2,Bye,1000000300\n"
)
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def dataset(db_session: Session, access: ProjectAccess) -> Dataset:
    """Two populations, and one author without any."""
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", population="camp"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created"
        ),
    )
    uploaded, _ = datasets_service.upload_dataset(
        db_session, access, "Two camps", BytesIO(AUTHORS_CSV), BytesIO(POSTS_CSV), mapping
    )
    return uploaded


@pytest.fixture
def post_run(
    db_session: Session, access: ProjectAccess, dataset: Dataset, example_modules: None
) -> Job:
    return run_module(db_session, access, MODULE, dataset.id)


@pytest.fixture
def author_run(
    db_session: Session, access: ProjectAccess, dataset: Dataset, example_modules: None
) -> Job:
    return run_module(db_session, access, AUTHOR_MODULE, dataset.id)


def results_url(project_id: int, job_id: int, export_format: str = "csv") -> str:
    return f"/api/projects/{project_id}/jobs/{job_id}/results?format={export_format}"


def exported_rows(session: Session, job: Job) -> list[list[str]]:
    _, content = service.export_results(session, job.project_id, job.id, ExportFormat.CSV)
    return list(csv.reader(io.StringIO(b"".join(content).decode("utf-8"), newline="")))


def dataset_dir(dataset: Dataset) -> Path:
    return settings.data_dir / dataset.storage_dir


def test_a_post_run_s_rows_keep_their_order_and_get_a_population(
    db_session: Session, post_run: Job
) -> None:
    assert exported_rows(db_session, post_run) == [
        ["post_id", "author_id", "text_length", "population"],
        ["p2", "a1", "4", "left"],
        ["p1", "a2", "5", "right"],
        ["p4", "a2", "3", "right"],
        ["p3", "a3", "8", ""],
    ]


def test_an_author_run_with_another_schema_is_exported_by_the_same_code(
    db_session: Session, author_run: Job
) -> None:
    assert exported_rows(db_session, author_run) == [
        ["author_id", "text_lengths", "population"],
        ["a1", "[4]", "left"],
        ["a2", "[5, 3]", "right"],
        ["a3", "[8]", ""],
    ]


def test_a_dataset_from_before_populations_gives_an_empty_population_column(
    db_session: Session, post_run: Job, dataset: Dataset
) -> None:
    # Datasets uploaded before #115 have no population column in authors.parquet.
    authors_path = dataset_dir(dataset) / "authors.parquet"
    pq.write_table(pq.read_table(authors_path).drop_columns("population"), authors_path)

    header, *rows = exported_rows(db_session, post_run)

    assert header[-1] == "population"
    assert len(rows) == 4
    assert {row[-1] for row in rows} == {""}


def test_a_csv_export_reads_each_batch_only_when_its_chunk_is_sent(
    db_session: Session, post_run: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    tables_read = 0
    iter_tables = StoredResults.iter_tables

    def counting(results: StoredResults) -> Iterator[pa.Table]:
        nonlocal tables_read
        for table in iter_tables(results):
            tables_read += 1
            yield table

    monkeypatch.setattr(StoredResults, "iter_tables", counting)

    _, content = service.export_results(
        db_session, post_run.project_id, post_run.id, ExportFormat.CSV
    )

    assert next(content).startswith(b'"post_id"')
    assert tables_read == 0
    assert next(content).startswith(b'"p2"')
    assert tables_read == 1
    assert len(list(content)) == 3
    assert tables_read == 4


@pytest.mark.parametrize("export_format", list(ExportFormat))
def test_an_export_leaves_the_run_directory_as_it_was(
    db_session: Session, post_run: Job, export_format: ExportFormat
) -> None:
    run_dir = service.run_directory(post_run.id)
    before = {path.name: path.read_bytes() for path in run_dir.iterdir()}

    _, content = service.export_results(db_session, post_run.project_id, post_run.id, export_format)
    assert b"".join(content)

    assert {path.name: path.read_bytes() for path in run_dir.iterdir()} == before


@pytest.mark.parametrize("export_format", list(ExportFormat))
def test_the_transaction_ends_before_the_content_is_sent(
    db_session: Session, post_run: Job, export_format: ExportFormat
) -> None:
    service.export_results(db_session, post_run.project_id, post_run.id, export_format)

    assert not db_session.in_transaction()


def test_a_finished_run_has_its_job_metadata_and_directories(
    db_session: Session, author_run: Job, dataset: Dataset
) -> None:
    run = service.find_finished_run(db_session, author_run.project_id, author_run.id)

    assert run.job.id == author_run.id
    assert run.run_dir == settings.data_dir / "results" / f"job_{author_run.id}"
    assert run.metadata == read_run_metadata(run.run_dir)
    assert run.dataset_dir == dataset_dir(dataset)


@pytest.mark.parametrize("status", [s for s in JobStatus if s is not JobStatus.SUCCEEDED])
def test_a_run_that_has_not_succeeded_is_refused(
    db_session: Session, post_run: Job, status: JobStatus
) -> None:
    post_run.status = status
    db_session.flush()

    with pytest.raises(JobNotSucceededError):
        service.find_finished_run(db_session, post_run.project_id, post_run.id)


@pytest.mark.parametrize("status", [JobStatus.SUCCEEDED, JobStatus.RUNNING])
def test_a_run_of_another_type_than_the_one_expected_is_not_found_whatever_its_status(
    db_session: Session, post_run: Job, status: JobStatus
) -> None:
    post_run.status = status
    db_session.flush()

    with pytest.raises(JobNotFoundError):
        service.find_finished_run(
            db_session, post_run.project_id, post_run.id, job_type="author_example"
        )


def test_a_run_of_the_expected_type_is_found(db_session: Session, post_run: Job) -> None:
    run = service.find_finished_run(
        db_session, post_run.project_id, post_run.id, job_type="example"
    )

    assert run.job.id == post_run.id


def test_a_run_of_another_project_is_not_found(
    db_session: Session, access: ProjectAccess, post_run: Job
) -> None:
    other = projects_service.create_project(db_session, access.user, "Other")

    with pytest.raises(JobNotFoundError):
        service.find_finished_run(db_session, other.id, post_run.id)


def test_a_member_downloads_a_csv(
    client: TestClient, db_session: Session, project: Project, post_run: Job
) -> None:
    add_to_project(db_session, project, make_user(db_session, email="member@lab.example"))
    log_in(client, "member@lab.example")

    response = client.get(results_url(project.id, post_run.id))

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="job-{post_run.id}-example.csv"'
    )
    assert response.text.startswith('"post_id","author_id","text_length","population"\n"p2","a1",4')


def test_a_member_downloads_a_workbook_that_says_where_it_came_from(
    client: TestClient, project: Project, author_run: Job, dataset: Dataset
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(results_url(project.id, author_run.id, "xlsx"))

    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX_MEDIA_TYPE
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="job-{author_run.id}-author_example.xlsx"'
    )
    workbook = load_workbook(BytesIO(response.content))
    assert list(workbook["Results"].iter_rows(values_only=True)) == [
        ("author_id", "text_lengths", "population"),
        ("a1", "[4]", "left"),
        ("a2", "[5, 3]", "right"),
        ("a3", "[8]", None),
    ]
    about = dict(workbook["About"].iter_rows(values_only=True))
    assert author_run.finished_at is not None
    assert json.loads(about.pop("Parameters")) == {"dataset_id": dataset.id}
    assert json.loads(about.pop("Provenance")) == {"prompt_version": "3"}
    assert about == {
        "Analysis": "author_example",
        "Analysis version": "2",
        "Job id": str(author_run.id),
        "Finished at": author_run.finished_at.isoformat(),
        "Dataset id": str(dataset.id),
        "Dataset folder": dataset_dir(dataset).name,
        "Note": "The scores are research estimates of traits in text, not a diagnosis of any "
        "person.",
    }


def test_a_run_over_the_excel_limit_is_refused_and_still_downloads_as_csv(
    client: TestClient, project: Project, post_run: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(export, "MAX_XLSX_ROWS", 4)
    log_in(client, OWNER_EMAIL)

    refused = client.get(results_url(project.id, post_run.id, "xlsx"))

    assert refused.status_code == 422
    body = refused.json()
    assert body["code"] == "not_exportable_to_excel"
    assert body["message"].endswith("Download it as CSV instead.")
    assert (body["details"]["rows"], body["details"]["max_rows"]) == (4, 3)
    assert client.get(results_url(project.id, post_run.id, "csv")).status_code == 200


def test_an_unfinished_run_is_a_409(
    client: TestClient, db_session: Session, project: Project, post_run: Job
) -> None:
    post_run.status = JobStatus.FAILED
    db_session.flush()
    log_in(client, OWNER_EMAIL)

    response = client.get(results_url(project.id, post_run.id))

    assert response.status_code == 409
    assert response.json()["code"] == "job_not_succeeded"


def test_a_run_under_another_project_s_path_and_a_missing_one_are_404(
    client: TestClient, db_session: Session, access: ProjectAccess, project: Project, post_run: Job
) -> None:
    other = projects_service.create_project(db_session, access.user, "Other")
    log_in(client, OWNER_EMAIL)

    for url in (results_url(other.id, post_run.id), results_url(project.id, MISSING_JOB_ID)):
        response = client.get(url)

        assert response.status_code == 404
        assert response.json()["code"] == "job_not_found"


def test_a_non_member_is_refused(
    client: TestClient, db_session: Session, project: Project, post_run: Job
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.get(results_url(project.id, post_run.id)).status_code == 403


@pytest.mark.parametrize("query", ["", "?format=pdf"])
def test_a_missing_or_unknown_format_is_invalid(
    client: TestClient, project: Project, query: str
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(f"/api/projects/{project.id}/jobs/{MISSING_JOB_ID}/results{query}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_the_api_schema_lists_both_file_types(client: TestClient) -> None:
    path = "/api/projects/{project_id}/jobs/{job_id}/results"

    responses = client.get("/openapi.json").json()["paths"][path]["get"]["responses"]

    assert set(responses["200"]["content"]) == {"text/csv", XLSX_MEDIA_TYPE}
