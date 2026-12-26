"""The endpoints that read an emotions run's scores per author and per population (#125).

And per population over time (#174).
"""

import csv
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.shared import export
from tests.auth_helpers import OWNER_EMAIL, log_in, make_user
from tests.emotions.helpers import MISSING_JOB_ID
from tests.projects.helpers import add_to_project

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# The authors' file has no weighting; a population file names its own.
FILE_NAMES = {"authors": "authors", "populations": "populations-author-weighted"}
URLS = [
    "authors",
    "populations",
    "authors/download?format=csv",
    "authors/download?format=xlsx",
    "populations/download?format=csv",
    "populations/download?format=xlsx",
    "populations/over-time?resolution=week",
    "populations/over-time/download?resolution=week&format=csv",
    "populations/over-time/download?resolution=week&format=xlsx",
    "post-days",
]


def run_url(project_id: int, job_id: int, path: str) -> str:
    return f"/api/projects/{project_id}/emotions/runs/{job_id}/{path}"


def test_a_member_reads_a_page_of_authors(
    client: TestClient, db_session: Session, project: Project, camp_run: Job
) -> None:
    add_to_project(db_session, project, make_user(db_session, email="member@lab.example"))
    log_in(client, "member@lab.example")

    response = client.get(run_url(project.id, camp_run.id, "authors?page=2&page_size=2"))

    assert response.status_code == 200
    body = response.json()
    assert [(row["author_id"], row["population"]) for row in body["items"]] == [
        ("a2", "beta"),
        ("n1", None),
    ]
    assert body["items"][1]["post_count"] == 2
    assert body["items"][1]["scores"]["emotion_joy"] == pytest.approx(0.6, abs=1e-6)
    assert (body["total"], body["page"], body["page_size"]) == (5, 2, 2)
    assert body["aggregation_version"] == "3"
    assert body["provenance"]["models"] == {
        "Horizon-Labs/multilingual-sentiment-base": "527798bdff86b0e3edf1df2a61361879ca41e7ec",
        "Horizon-Labs/multilingual-emotions-base": "e45e74a580a979d0be0fa6e2576da93e3ce759d2",
    }
    assert body["note"].startswith("The scores are research estimates")


def test_a_member_reads_every_population(
    client: TestClient, project: Project, camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(run_url(project.id, camp_run.id, "populations"))

    assert response.status_code == 200
    body = response.json()
    assert [(row["population"], row["author_count"]) for row in body["items"]] == [
        ("alpha", 1),
        ("beta", 2),
        (None, 2),
    ]
    assert body["post_count"] == 8
    assert body["aggregation_version"] == "3"
    assert "models" in body["provenance"]
    assert body["note"].startswith("The scores are research estimates")


@pytest.mark.parametrize("table", ["authors", "populations"])
def test_a_csv_download_matches_the_api(
    client: TestClient, project: Project, camp_run: Job, table: str
) -> None:
    log_in(client, OWNER_EMAIL)
    listed = client.get(run_url(project.id, camp_run.id, table)).json()["items"]

    response = client.get(run_url(project.id, camp_run.id, f"{table}/download?format=csv"))

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="job-{camp_run.id}-emotions-{FILE_NAMES[table]}.csv"'
    )
    rows = list(csv.DictReader(io.StringIO(response.text, newline="")))
    keys = ["author_id", "population"] if table == "authors" else ["population"]
    count = "post_count" if table == "authors" else "author_count"
    assert [
        {
            **{key: row[key] or None for key in keys},
            count: int(row[count]),
            "scores": {name: float(row[name]) for name in listed[0]["scores"]},
        }
        for row in rows
    ] == listed


@pytest.mark.parametrize("table", ["authors", "populations"])
def test_a_member_downloads_a_workbook(
    client: TestClient, project: Project, camp_run: Job, table: str
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(run_url(project.id, camp_run.id, f"{table}/download?format=xlsx"))

    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX_MEDIA_TYPE
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="job-{camp_run.id}-emotions-{FILE_NAMES[table]}.xlsx"'
    )


def test_authors_over_the_excel_limit_are_refused_and_still_download_as_csv(
    client: TestClient, project: Project, camp_run: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(export, "MAX_XLSX_CELLS", 100)
    log_in(client, OWNER_EMAIL)

    refused = client.get(run_url(project.id, camp_run.id, "authors/download?format=xlsx"))

    assert refused.status_code == 422
    body = refused.json()
    assert body["code"] == "not_exportable_to_excel"
    assert body["message"].endswith("Download it as CSV instead.")
    assert (body["details"]["rows"], body["details"]["columns"]) == (5, 41)
    csv_url = run_url(project.id, camp_run.id, "authors/download?format=csv")
    assert client.get(csv_url).status_code == 200


def test_a_member_reads_the_populations_over_time(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    path = "populations/over-time?resolution=week&from=2026-11-30&to=2026-12-31"

    response = client.get(run_url(project.id, dated_camp_run.id, path))

    assert response.status_code == 200
    body = response.json()
    assert [
        (row["period_start"], row["population"], row["post_count"], row["author_count"])
        for row in body["items"]
    ] == [("2026-11-30", "beta", 4, 2), ("2026-11-30", None, 2, 2)]
    assert body["items"][0]["scores"]["emotion_joy"] == pytest.approx(0.5, abs=1e-6)
    assert body["aggregation_version"] == "3"
    assert "models" in body["provenance"]
    assert body["note"].startswith("The scores are research estimates")


def test_a_member_reads_the_populations_by_year(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    path = "populations/over-time?resolution=year"

    response = client.get(run_url(project.id, dated_camp_run.id, path))

    assert response.status_code == 200
    assert [
        (row["period_start"], row["population"], row["post_count"], row["author_count"])
        for row in response.json()["items"]
    ] == [("2026-01-01", "alpha", 1, 1), ("2026-01-01", "beta", 4, 2), ("2026-01-01", None, 3, 2)]


def test_a_range_without_posts_is_an_empty_list(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    path = "populations/over-time?resolution=day&from=2027-01-01"

    response = client.get(run_url(project.id, dated_camp_run.id, path))

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_the_start_of_the_range_is_read_only_from_from(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    path = "populations/over-time?resolution=day&from_=2026-12-02"

    response = client.get(run_url(project.id, dated_camp_run.id, path))

    assert response.status_code == 200
    # Read as from, it would leave only the two rows of 2/12.
    days = [row["period_start"] for row in response.json()["items"]]
    assert (days[0], len(days)) == ("2026-11-29", 7)


def test_a_csv_download_over_time_matches_the_api(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    query = "resolution=day&from=2026-11-30&to=2026-12-01"
    listed = client.get(run_url(project.id, dated_camp_run.id, f"populations/over-time?{query}"))

    response = client.get(
        run_url(project.id, dated_camp_run.id, f"populations/over-time/download?{query}&format=csv")
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="job-{dated_camp_run.id}-emotions-populations-by-day-'
        'author-weighted.csv"'
    )
    rows = list(csv.DictReader(io.StringIO(response.text, newline="")))
    items = listed.json()["items"]
    assert len(items) == 3
    assert [
        {
            "period_start": row["period_start"],
            "population": row["population"] or None,
            "post_count": int(row["post_count"]),
            "author_count": int(row["author_count"]),
            "scores": {name: float(row[name]) for name in items[0]["scores"]},
        }
        for row in rows
    ] == items


def test_a_member_downloads_a_workbook_over_time(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    path = "populations/over-time/download?resolution=month&format=xlsx"

    response = client.get(run_url(project.id, dated_camp_run.id, path))

    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX_MEDIA_TYPE
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="job-{dated_camp_run.id}-emotions-populations-by-month-'
        'author-weighted.xlsx"'
    )


def test_populations_over_time_over_the_excel_limit_are_refused_and_still_download_as_csv(
    client: TestClient, project: Project, dated_camp_run: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(export, "MAX_XLSX_CELLS", 100)
    log_in(client, OWNER_EMAIL)
    path = "populations/over-time/download?resolution=day"

    refused = client.get(run_url(project.id, dated_camp_run.id, f"{path}&format=xlsx"))

    assert refused.status_code == 422
    body = refused.json()
    assert body["code"] == "not_exportable_to_excel"
    assert body["message"].endswith("Download it as CSV instead.")
    assert (body["details"]["rows"], body["details"]["columns"]) == (7, 42)
    assert (
        client.get(run_url(project.id, dated_camp_run.id, f"{path}&format=csv")).status_code == 200
    )


@pytest.mark.parametrize("path", URLS)
def test_another_type_another_project_or_a_missing_job_is_404(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    camp_run: Job,
    path: str,
) -> None:
    other = projects_service.create_project(db_session, access.user, "Other")
    log_in(client, OWNER_EMAIL)
    urls = [run_url(other.id, camp_run.id, path), run_url(project.id, MISSING_JOB_ID, path)]
    for url in urls:
        response = client.get(url)

        assert response.status_code == 404
        assert response.json()["code"] == "job_not_found"

    camp_run.type = "questionnaire"
    db_session.flush()
    response = client.get(run_url(project.id, camp_run.id, path))

    assert response.status_code == 404
    assert response.json()["code"] == "job_not_found"


@pytest.mark.parametrize("path", URLS)
def test_an_unfinished_run_is_a_409(
    client: TestClient, db_session: Session, project: Project, camp_run: Job, path: str
) -> None:
    camp_run.status = JobStatus.RUNNING
    db_session.flush()
    log_in(client, OWNER_EMAIL)

    response = client.get(run_url(project.id, camp_run.id, path))

    assert response.status_code == 409
    assert response.json()["code"] == "job_not_succeeded"


@pytest.mark.parametrize("path", URLS)
def test_a_non_member_is_refused(
    client: TestClient, db_session: Session, project: Project, camp_run: Job, path: str
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.get(run_url(project.id, camp_run.id, path)).status_code == 403


@pytest.mark.parametrize(
    "path",
    [
        "authors?page_size=101",
        "authors?page=0",
        "authors/download",
        "authors/download?format=pdf",
        "populations/download",
        "populations/over-time",
        "populations/over-time?resolution=quarter",
        "populations/over-time?resolution=day&from=2026-13-01",
        "populations/over-time?resolution=day&from=2026-12-02&to=2026-12-01",
        "populations/over-time/download?format=csv",
        "populations/over-time/download?resolution=day",
        "populations/over-time/download?resolution=day&from=2026-12-02&to=2026-12-01&format=csv",
    ],
)
def test_invalid_query_parameters_are_rejected(
    client: TestClient, project: Project, path: str
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(run_url(project.id, MISSING_JOB_ID, path))

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_the_api_schema_lists_both_file_types_of_each_download(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    for table in ("authors", "populations", "populations/over-time"):
        path = f"/api/projects/{{project_id}}/emotions/runs/{{job_id}}/{table}/download"
        responses = paths[path]["get"]["responses"]
        assert set(responses["200"]["content"]) == {"text/csv", XLSX_MEDIA_TYPE}
