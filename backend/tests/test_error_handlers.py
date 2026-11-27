import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from src.exceptions import AppError
from src.main import create_app


class ProjectNameTakenError(AppError):
    status_code = 409
    code = "project_name_taken"


class NoPostsKeptError(AppError):
    status_code = 422
    code = "no_posts_kept"


class ForgotItsCodeError(AppError):
    status_code = 422


class LoginIn(BaseModel):
    email: str
    password: str


@pytest.fixture
def app() -> FastAPI:
    app = create_app()

    @app.get("/raises/{name}")
    def raises(name: str) -> None:
        errors: dict[str, AppError] = {
            "taken": ProjectNameTakenError("A project with this name already exists."),
            "report": NoPostsKeptError("No posts were kept.", details={"posts_read": 3}),
            "no-code": ForgotItsCodeError("Something went wrong."),
        }
        raise errors[name]

    @app.post("/login")
    def login(body: LoginIn) -> None:
        pass

    @app.get("/items")
    def items(page: int) -> None:
        pass

    @app.get("/forbidden")
    def forbidden() -> None:
        raise HTTPException(status_code=403, detail="Not your project.")

    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def test_app_error_becomes_error_response_with_its_status_and_code(client: TestClient) -> None:
    response = client.get("/raises/taken")

    assert response.status_code == 409
    assert response.json() == {
        "code": "project_name_taken",
        "message": "A project with this name already exists.",
        "details": None,
    }


def test_app_error_details_reach_the_client(client: TestClient) -> None:
    response = client.get("/raises/report")

    assert response.status_code == 422
    assert response.json()["details"] == {"posts_read": 3}


def test_app_error_subclass_without_a_code_fails_loudly(client: TestClient) -> None:
    with pytest.raises(AttributeError, match="code"):
        client.get("/raises/no-code")


def test_invalid_body_lists_each_field_without_echoing_the_input(client: TestClient) -> None:
    response = client.post("/login", json={"password": "my secret password", "email": 5})

    assert response.status_code == 422
    body = response.json()
    assert (body["code"], body["message"]) == ("validation_error", "Invalid request.")
    assert body["details"] == [
        {"location": "body", "field": "email", "message": "Input should be a valid string"}
    ]
    assert "my secret password" not in response.text


def test_invalid_query_parameter_is_reported_with_its_location(client: TestClient) -> None:
    response = client.get("/items?page=x")

    assert response.status_code == 422
    assert response.json()["details"] == [
        {
            "location": "query",
            "field": "page",
            "message": "Input should be a valid integer, unable to parse string as an integer",
        }
    ]


def test_unknown_route_returns_error_response(client: TestClient) -> None:
    response = client.get("/no-such-route")

    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "Not Found", "details": None}


def test_http_exception_keeps_its_detail_as_the_message(client: TestClient) -> None:
    response = client.get("/forbidden")

    assert response.status_code == 403
    assert response.json() == {
        "code": "forbidden",
        "message": "Not your project.",
        "details": None,
    }


def test_wrong_method_keeps_the_allow_header(client: TestClient) -> None:
    response = client.post("/forbidden")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"
    assert response.headers["allow"] == "GET"
