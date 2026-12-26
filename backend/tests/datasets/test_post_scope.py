"""The days and languages a run's post filters choose from (#253)."""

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

# p5 is written on 31 Dec 2020 in UTC, and is the first day only if read as UTC.
BLANK_LANG_POSTS_CSV = b"""id,author,body,created_utc,lang
p1,a1,First of a1,2021-01-05T10:00:00Z,en
p2,a1,Second of a1,2021-01-06T10:00:00Z,
p3,a2,First of a2,2021-01-07T10:00:00Z," "
p4,a2,Second of a2,2021-01-08T10:00:00Z,en
p5,a3,Only post of a3,2020-12-31T23:30:00Z,he
p6,a4,Only post of a4,2021-02-01T10:00:00Z,en
"""

# p2's "en " is the language en, and p4's code is longer than a run's filter takes.
PADDED_LANG_POSTS_CSV = f"""id,author,body,created_utc,lang
p1,a1,First of a1,2021-01-05T10:00:00Z,en
p2,a1,Second of a1,2021-01-06T10:00:00Z,"en "
p3,a2,First of a2,2021-01-07T10:00:00Z,he
p4,a3,Only post of a3,2021-01-08T10:00:00Z,{"x" * 36}
p5,a4,Only post of a4,2021-01-09T10:00:00Z,he
""".encode()


def upload(
    client: TestClient,
    project_id: int,
    mapping: str = DATED_MAPPING_JSON,
    posts_csv: bytes = DATED_POSTS_CSV,
) -> int:
    response = client.post(
        f"/api/projects/{project_id}/datasets",
        data={"name": "Dated posts", "mapping": mapping},
        files={
            "authors_file": ("authors.csv", DATED_AUTHORS_CSV, "text/csv"),
            "posts_file": ("posts.csv", posts_csv, "text/csv"),
        },
    )
    assert response.status_code == 201
    return int(response.json()["id"])


def post_scope(client: TestClient, project_id: int, dataset_id: int) -> Response:
    return client.get(f"/api/projects/{project_id}/datasets/{dataset_id}/post-scope")


def test_a_member_reads_the_first_and_last_post_day_and_the_languages_by_posts(
    client: TestClient, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, project.id)

    response = post_scope(client, project.id, dataset_id)

    assert response.status_code == 200
    assert response.json() == {
        "first_post_day": "2020-01-01",
        "last_post_day": "2022-03-03",
        "languages": [{"language": "en", "posts": 4}, {"language": "he", "posts": 2}],
    }


def test_empty_and_blank_languages_are_left_out(client: TestClient, project: Project) -> None:
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, project.id, posts_csv=BLANK_LANG_POSTS_CSV)

    response = post_scope(client, project.id, dataset_id)

    assert response.json() == {
        "first_post_day": "2020-12-31",
        "last_post_day": "2021-02-01",
        "languages": [{"language": "en", "posts": 3}, {"language": "he", "posts": 1}],
    }


def test_a_padded_language_is_offered_trimmed_and_the_filter_counts_it(
    client: TestClient, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, project.id, posts_csv=PADDED_LANG_POSTS_CSV)

    offered = post_scope(client, project.id, dataset_id).json()["languages"]
    counted = client.post(
        f"/api/projects/{project.id}/datasets/{dataset_id}/selection-count",
        json={"post_filters": [{"kind": "languages", "languages": ["en"]}]},
    )

    # The code longer than LanguageCode allows is not offered.
    assert offered == [{"language": "en", "posts": 2}, {"language": "he", "posts": 2}]
    assert counted.json()["posts"] == 2


def test_a_dataset_that_did_not_map_lang_has_no_languages(
    client: TestClient, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    mapping = json.loads(DATED_MAPPING_JSON)
    del mapping["posts"]["lang"]
    dataset_id = upload(client, project.id, json.dumps(mapping))

    response = post_scope(client, project.id, dataset_id)

    assert response.status_code == 200
    assert response.json() == {
        "first_post_day": "2020-01-01",
        "last_post_day": "2022-03-03",
        "languages": None,
    }


def test_a_dataset_of_another_project_is_404(
    client: TestClient, db_session: Session, owner: User, project: Project
) -> None:
    other = projects_service.create_project(db_session, owner, "Other")
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, other.id)

    response = post_scope(client, project.id, dataset_id)

    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"


def test_a_non_member_cannot_read_it(
    client: TestClient, db_session: Session, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)
    dataset_id = upload(client, project.id)
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")

    assert post_scope(client, project.id, dataset_id).status_code == 403
