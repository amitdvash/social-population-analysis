"""The count of the authors and posts a run would read, before it is started (#252)."""

import json

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.projects import service as projects_service
from src.projects.models import Project
from tests.auth_helpers import OWNER_EMAIL, log_in, make_user
from tests.datasets.helpers import DATED_AUTHORS_CSV, DATED_MAPPING_JSON, DATED_POSTS_CSV

pytestmark = pytest.mark.usefixtures("data_dir")

ENGLISH = {"kind": "languages", "languages": ["en"]}
EVERYONE = {
    "authors": 4,
    "posts": 6,
    "populations": [
        {"population": "IL", "authors": 2, "posts": 3},
        {"population": "US", "authors": 2, "posts": 3},
    ],
}


def upload_dated(client: TestClient, project_id: int, mapping: str = DATED_MAPPING_JSON) -> int:
    response = client.post(
        f"/api/projects/{project_id}/datasets",
        data={"name": "Dated posts", "mapping": mapping},
        files={
            "authors_file": ("authors.csv", DATED_AUTHORS_CSV, "text/csv"),
            "posts_file": ("posts.csv", DATED_POSTS_CSV, "text/csv"),
        },
    )
    assert response.status_code == 201
    return int(response.json()["id"])


def count(client: TestClient, project_id: int, dataset_id: int, body: object) -> Response:
    return client.post(
        f"/api/projects/{project_id}/datasets/{dataset_id}/selection-count", json=body
    )


@pytest.fixture
def dataset_id(client: TestClient, project: Project) -> int:
    log_in(client, OWNER_EMAIL)
    return upload_dated(client, project.id)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param({}, EVERYONE, id="everything"),
        pytest.param(
            {"post_filters": [ENGLISH]},
            {
                "authors": 3,
                "posts": 4,
                "populations": [
                    {"population": "IL", "authors": 2, "posts": 2},
                    {"population": "US", "authors": 1, "posts": 2},
                ],
            },
            id="filters",
        ),
        pytest.param(
            {
                "post_filters": [ENGLISH, {"kind": "date_range", "first_day": "2021-01-01"}],
                "populations": ["US", "IL", None],
            },
            {
                "authors": 1,
                "posts": 2,
                "populations": [
                    {"population": "US", "authors": 1, "posts": 2},
                    {"population": "IL", "authors": 0, "posts": 0},
                    {"population": None, "authors": 0, "posts": 0},
                ],
            },
            id="filters and populations",
        ),
    ],
)
def test_a_member_counts_what_a_run_would_read(
    client: TestClient,
    project: Project,
    dataset_id: int,
    body: dict[str, object],
    expected: dict[str, object],
) -> None:
    response = count(client, project.id, dataset_id, body)

    assert response.status_code == 200
    assert response.json() == expected


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"post_filters": []}, id="an empty filter list"),
        pytest.param({"populations": ["IL", "IL"]}, id="a population twice"),
        pytest.param(
            {
                "post_filters": [
                    {"kind": "date_range", "first_day": "2022-01-02", "last_day": "2022-01-01"}
                ]
            },
            id="a reversed date range",
        ),
        pytest.param({"populations": [{"population": "IL", "authors": 1}]}, id="a sample size"),
    ],
)
def test_an_invalid_selection_is_422(
    client: TestClient, project: Project, dataset_id: int, body: dict[str, object]
) -> None:
    response = count(client, project.id, dataset_id, body)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_languages_on_a_dataset_that_did_not_map_lang_are_422(
    client: TestClient, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    mapping = json.loads(DATED_MAPPING_JSON)
    del mapping["posts"]["lang"]
    dataset_id = upload_dated(client, project.id, json.dumps(mapping))

    response = count(client, project.id, dataset_id, {"post_filters": [ENGLISH]})

    assert response.status_code == 422
    assert response.json()["code"] == "filter_column_not_mapped"


def test_a_dataset_of_another_project_is_404(
    client: TestClient, db_session: Session, owner: User, project: Project
) -> None:
    other = projects_service.create_project(db_session, owner, "Other")
    log_in(client, OWNER_EMAIL)
    dataset_id = upload_dated(client, other.id)

    response = count(client, project.id, dataset_id, {})

    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"


def test_a_non_member_cannot_count(
    client: TestClient, db_session: Session, project: Project, dataset_id: int
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert count(client, project.id, dataset_id, {}).status_code == 403
