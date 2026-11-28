from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.accounts.models import User
from src.projects import service
from src.projects.constants import PROJECT_NAME_MAX_LENGTH
from src.projects.dependencies import get_project_member
from src.projects.models import Project
from src.projects.types import ProjectAccess
from tests.auth_helpers import log_in, make_user
from tests.projects.helpers import add_to_project

OWNER_EMAIL = "owner@lab.example"
MEMBER_EMAIL = "member@lab.example"
ADMIN_EMAIL = "admin@lab.example"
MISSING_PROJECT_ID = 999_999


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    """The app plus an endpoint from "another module" that is scoped to a project."""

    @app.get("/api/projects/{project_id}/test-data")
    def project_data(
        access: Annotated[ProjectAccess, Depends(get_project_member)],
    ) -> dict[str, int]:
        return {"project_id": access.project_id}

    return app


@pytest.fixture
def owner(db_session: Session) -> User:
    return make_user(db_session, email=OWNER_EMAIL)


@pytest.fixture
def member(db_session: Session) -> User:
    return make_user(db_session, email=MEMBER_EMAIL)


@pytest.fixture
def admin(db_session: Session) -> User:
    return make_user(db_session, email=ADMIN_EMAIL, role=Role.ADMIN)


@pytest.fixture
def project(db_session: Session, owner: User, member: User) -> Project:
    project = service.create_project(db_session, owner, "Pilot")
    add_to_project(db_session, project, member)
    return project


def test_every_endpoint_needs_a_login(client: TestClient) -> None:
    assert client.get("/api/projects").status_code == 401


def test_create_project_returns_201_with_the_creator_as_owner(
    client: TestClient, owner: User
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.post("/api/projects", json={"name": "  Pilot  "})

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Pilot"
    assert body["my_role"] == "owner"
    assert set(body) == {"id", "name", "created_at", "my_role"}


@pytest.mark.parametrize("name", ["", "   ", "x" * (PROJECT_NAME_MAX_LENGTH + 1)])
def test_create_project_rejects_an_invalid_name_with_422(
    client: TestClient, owner: User, name: str
) -> None:
    log_in(client, OWNER_EMAIL)

    assert client.post("/api/projects", json={"name": name}).status_code == 422


def test_list_projects_returns_a_page(client: TestClient, member: User, project: Project) -> None:
    log_in(client, MEMBER_EMAIL)

    response = client.get("/api/projects", params={"page": 1, "page_size": 10})

    assert response.status_code == 200
    body = response.json()
    assert [(p["id"], p["my_role"]) for p in body["items"]] == [(project.id, "member")]
    assert (body["total"], body["page"], body["page_size"]) == (1, 1, 10)


def test_list_projects_rejects_an_invalid_page_size_with_422(
    client: TestClient, member: User
) -> None:
    log_in(client, MEMBER_EMAIL)

    assert client.get("/api/projects", params={"page_size": 0}).status_code == 422


def test_member_opens_the_project(client: TestClient, member: User, project: Project) -> None:
    log_in(client, MEMBER_EMAIL)

    response = client.get(f"/api/projects/{project.id}")

    assert response.status_code == 200
    assert response.json()["my_role"] == "member"


@pytest.mark.parametrize("path", ["", "/members", "/test-data"])
@pytest.mark.parametrize("existing", [True, False])
def test_non_member_gets_403_under_the_project_whether_or_not_it_exists(
    client: TestClient, db_session: Session, project: Project, path: str, existing: bool
) -> None:
    make_user(db_session, email="outsider@lab.example")
    log_in(client, "outsider@lab.example")
    project_id = project.id if existing else MISSING_PROJECT_ID

    response = client.get(f"/api/projects/{project_id}{path}")

    assert response.status_code == 403
    assert response.json()["code"] == "project_access_denied"


def test_admin_opens_any_project_without_a_role(
    client: TestClient, admin: User, project: Project
) -> None:
    log_in(client, ADMIN_EMAIL)

    response = client.get(f"/api/projects/{project.id}")

    assert response.status_code == 200
    assert response.json()["my_role"] is None


def test_admin_gets_404_for_a_missing_project(client: TestClient, admin: User) -> None:
    log_in(client, ADMIN_EMAIL)

    response = client.get(f"/api/projects/{MISSING_PROJECT_ID}/test-data")

    assert response.status_code == 404
    assert response.json()["code"] == "project_not_found"


def test_member_lists_the_members(
    client: TestClient, owner: User, member: User, project: Project
) -> None:
    log_in(client, MEMBER_EMAIL)

    response = client.get(f"/api/projects/{project.id}/members")

    assert response.status_code == 200
    body = response.json()
    assert [(m["user_id"], m["role"]) for m in body] == [
        (owner.id, "owner"),
        (member.id, "member"),
    ]
    assert body[0]["email"] == OWNER_EMAIL
    assert set(body[0]) == {"user_id", "email", "full_name", "role", "is_active", "added_at"}


def test_owner_adds_a_member_with_201(
    client: TestClient, db_session: Session, owner: User, project: Project
) -> None:
    colleague = make_user(db_session, email="colleague@lab.example")
    log_in(client, OWNER_EMAIL)

    response = client.post(
        f"/api/projects/{project.id}/members", json={"email": "colleague@lab.example"}
    )

    assert response.status_code == 201
    assert response.json()["user_id"] == colleague.id
    assert response.json()["role"] == "member"


def test_admin_who_is_not_a_member_adds_an_owner(
    client: TestClient, db_session: Session, admin: User, project: Project
) -> None:
    make_user(db_session, email="colleague@lab.example")
    log_in(client, ADMIN_EMAIL)

    response = client.post(
        f"/api/projects/{project.id}/members",
        json={"email": "colleague@lab.example", "role": "owner"},
    )

    assert response.status_code == 201
    assert response.json()["role"] == "owner"


def test_a_member_cannot_add_or_remove_members(
    client: TestClient, owner: User, member: User, project: Project
) -> None:
    log_in(client, MEMBER_EMAIL)

    added = client.post(f"/api/projects/{project.id}/members", json={"email": OWNER_EMAIL})
    removed = client.delete(f"/api/projects/{project.id}/members/{owner.id}")

    assert (added.status_code, removed.status_code) == (403, 403)
    assert added.json()["code"] == removed.json()["code"] == "project_owner_required"


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"email": "nobody@lab.example"}, 404, "user_not_found"),
        ({"email": MEMBER_EMAIL}, 409, "already_member"),
        ({"email": MEMBER_EMAIL, "role": "admin"}, 422, "validation_error"),
    ],
)
def test_add_member_errors(
    client: TestClient, owner: User, project: Project, body: dict[str, str], status: int, code: str
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.post(f"/api/projects/{project.id}/members", json=body)

    assert response.status_code == status
    assert response.json()["code"] == code


def test_removed_member_loses_access_on_the_next_request(
    client: TestClient, owner: User, member: User, project: Project
) -> None:
    log_in(client, MEMBER_EMAIL)
    assert client.get(f"/api/projects/{project.id}").status_code == 200

    log_in(client, OWNER_EMAIL)
    assert client.delete(f"/api/projects/{project.id}/members/{member.id}").status_code == 204
    log_in(client, MEMBER_EMAIL)

    assert client.get(f"/api/projects/{project.id}").status_code == 403


def test_removing_a_user_not_in_the_project_returns_404(
    client: TestClient, admin: User, owner: User, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.delete(f"/api/projects/{project.id}/members/{admin.id}")

    assert response.status_code == 404
    assert response.json()["code"] == "member_not_found"


def test_removing_the_last_active_owner_returns_400(
    client: TestClient, owner: User, project: Project
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.delete(f"/api/projects/{project.id}/members/{owner.id}")

    assert response.status_code == 400
    assert response.json()["code"] == "last_active_owner"
