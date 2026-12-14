from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.datasets.models import Dataset
from src.projects import service as projects_service
from src.projects.models import Project
from tests.auth_helpers import log_in, make_user
from tests.datasets.conftest import OWNER_EMAIL
from tests.datasets.helpers import (
    AUTHORS_CSV,
    MAPPING_JSON,
    POSTS_CSV,
    SAMPLE_REPORT,
    dataset_count,
    saved_files,
)

# Every upload writes under a DATA_DIR of the test's own.
pytestmark = pytest.mark.usefixtures("data_dir")


def datasets_url(project_id: int) -> str:
    return f"/api/projects/{project_id}/datasets"


def upload(
    client: TestClient, project_id: int, name: str = "Pilot tweets", mapping: str = MAPPING_JSON
) -> Response:
    return client.post(
        datasets_url(project_id),
        data={"name": name, "mapping": mapping},
        files={
            "authors_file": ("authors.csv", AUTHORS_CSV, "text/csv"),
            "posts_file": ("posts.csv", POSTS_CSV, "text/csv"),
        },
    )


def test_a_member_uploads_a_dataset_and_gets_its_report(
    client: TestClient, db_session: Session, data_dir: Path, owner: User, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)

    response = upload(client, project.id, name="  Pilot tweets  ")

    assert response.status_code == 201
    body = response.json()
    assert body["project_id"] == project.id
    assert body["name"] == "Pilot tweets"
    assert body["uploaded_by"] == {"user_id": owner.id, "full_name": owner.full_name}
    assert body["report"] == SAMPLE_REPORT
    assert "storage_dir" not in body and "column_mapping" not in body
    dataset = db_session.scalars(select(Dataset)).one()
    assert dataset.column_mapping["posts"]["text"] == "body"
    # Only the two Parquet files remain: no CSVs, nothing in staging.
    dataset_dir = data_dir / dataset.storage_dir
    assert saved_files(data_dir) == [
        dataset_dir / "authors.parquet",
        dataset_dir / "posts.parquet",
    ]


def test_an_upload_with_a_population_column_reports_and_stores_its_counts(
    client: TestClient, db_session: Session, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    mapping = MAPPING_JSON.replace(
        '"username": "username",', '"username": "username", "population": "country",'
    )

    response = upload(client, project.id, mapping=mapping)

    assert response.status_code == 201
    report = response.json()["report"]
    assert report["population_counts"] == {"IL": 2, "US": 1}
    assert report["authors_without_population"] == 0
    dataset = db_session.scalars(select(Dataset)).one()
    assert dataset.population_counts == {"IL": 2, "US": 1}


def test_a_mapping_that_is_not_a_column_mapping_is_422_naming_the_field(
    client: TestClient, db_session: Session, data_dir: Path, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)

    response = upload(client, project.id, mapping='{"authors": {}, "posts": {}}')

    assert response.status_code == 422
    fields = {error["field"] for error in response.json()["details"]}
    assert "mapping.authors.author_id" in fields
    assert dataset_count(db_session) == 0
    assert saved_files(data_dir) == []


def test_a_mapped_column_missing_from_its_file_is_422_and_saves_nothing(
    client: TestClient, db_session: Session, data_dir: Path, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)

    response = upload(client, project.id, mapping=MAPPING_JSON.replace('"body"', '"content"'))

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_column"
    assert "'content'" in response.json()["message"]
    assert dataset_count(db_session) == 0
    assert saved_files(data_dir) == []


def test_a_blank_name_is_422(client: TestClient, project: Project) -> None:
    log_in(client, OWNER_EMAIL)

    response = upload(client, project.id, name="   ")

    assert response.status_code == 422
    assert response.json()["details"][0]["field"] == "name"


def test_a_name_already_in_the_project_is_409_and_saves_nothing(
    client: TestClient, db_session: Session, data_dir: Path, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    upload(client, project.id)
    files_after_first = saved_files(data_dir)

    response = upload(client, project.id)

    assert response.status_code == 409
    assert response.json()["code"] == "dataset_name_taken"
    assert dataset_count(db_session) == 1
    assert saved_files(data_dir) == files_after_first


def test_another_project_may_use_the_same_name(
    client: TestClient, db_session: Session, owner: User, project: Project
) -> None:
    other = projects_service.create_project(db_session, owner, "Other")
    log_in(client, OWNER_EMAIL)
    upload(client, project.id)

    assert upload(client, other.id).status_code == 201


def test_a_non_member_cannot_upload_or_list(
    client: TestClient, db_session: Session, data_dir: Path, project: Project
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert upload(client, project.id).status_code == 403
    assert client.get(datasets_url(project.id)).status_code == 403
    assert dataset_count(db_session) == 0
    assert saved_files(data_dir) == []


def test_the_list_shows_the_project_s_datasets_newest_first(
    client: TestClient, db_session: Session, owner: User, project: Project
) -> None:
    other = projects_service.create_project(db_session, owner, "Other")
    log_in(client, OWNER_EMAIL)
    upload(client, project.id, name="First")
    upload(client, project.id, name="Second")
    upload(client, other.id, name="Elsewhere")

    response = client.get(datasets_url(project.id))

    assert response.status_code == 200
    body = response.json()
    assert [item["name"] for item in body["items"]] == ["Second", "First"]
    assert body["total"] == 2
    assert body["items"][0]["report"] == SAMPLE_REPORT
    assert body["items"][0]["uploaded_by"]["user_id"] == owner.id


def test_a_member_gets_the_dataset_s_stats(client: TestClient, project: Project) -> None:
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, project.id).json()["id"]

    response = client.get(f"{datasets_url(project.id)}/{dataset_id}/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["period"] == "month"
    assert body["posts_over_time"] == [
        {"start": "2001-09-01", "posts_by_population": [{"population": None, "posts": 3}]}
    ]
    # a3 kept no post; a1 and a2 kept one or two.
    assert body["posts_per_author"][:2] == [
        {"min_posts": 0, "max_posts": 0, "authors": 1},
        {"min_posts": 1, "max_posts": 10, "authors": 2},
    ]


def test_the_stats_of_another_project_s_dataset_are_404(
    client: TestClient, db_session: Session, owner: User, project: Project
) -> None:
    other = projects_service.create_project(db_session, owner, "Other")
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, other.id).json()["id"]

    response = client.get(f"{datasets_url(project.id)}/{dataset_id}/stats")

    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"


def test_a_non_member_cannot_read_the_stats(
    client: TestClient, db_session: Session, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, project.id).json()["id"]
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert client.get(f"{datasets_url(project.id)}/{dataset_id}/stats").status_code == 403
