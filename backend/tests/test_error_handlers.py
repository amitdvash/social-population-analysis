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

    @app.get("/http/{status_code}")
    def http_error(status_code: int) -> None:
        raise HTTPException(status_code=status_code)

    @app.get("/structured")
    def structured() -> None:
        raise HTTPException(status_code=400, detail={"rows": [3, 7]})

    @app.get("/crash")
    def crash() -> None:
        raise RuntimeError("database password is hunter2")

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


def test_app_error_subclass_without_a_code_fails_when_defined() -> None:
    with pytest.raises(TypeError, match="ForgotItsCodeError must set `code`"):

        class ForgotItsCodeError(AppError):
            status_code = 422


def test_app_error_subclass_inherits_a_code_from_its_parent() -> None:
    class ProjectNameStillTakenError(ProjectNameTakenError):
        pass

    assert ProjectNameStillTakenError.code == "project_name_taken"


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


@pytest.mark.parametrize(
    ("status_code", "code"), [(413, "content_too_large"), (429, "too_many_requests")]
)
def test_http_error_codes_are_fixed_strings(
    client: TestClient, status_code: int, code: str
) -> None:
    assert client.get(f"/http/{status_code}").json()["code"] == code


def test_unknown_http_status_gets_the_fallback_code_and_message(client: TestClient) -> None:
    response = client.get("/http/499")

    assert response.status_code == 499
    assert response.json() == {"code": "http_error", "message": "Request failed.", "details": None}


def test_structured_http_exception_detail_goes_to_details(client: TestClient) -> None:
    response = client.get("/structured")

    assert response.json() == {
        "code": "bad_request",
        "message": "Request failed.",
        "details": {"rows": [3, 7]},
    }


def test_unexpected_error_returns_a_fixed_message(app: FastAPI) -> None:
    # Starlette re-raises after the handler so the server can log it; the client still
    # gets the handler's response.
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get("/crash")

    assert response.status_code == 500
    assert response.json() == {
        "code": "internal_error",
        "message": "Something went wrong.",
        "details": None,
    }
    assert "hunter2" not in response.text


def test_openapi_declares_error_response_for_every_operation() -> None:
    openapi = create_app().openapi()

    error_ref = {"$ref": "#/components/schemas/ErrorResponse"}
    for path in openapi["paths"].values():
        for operation in path.values():
            default = operation["responses"]["default"]
            assert default["content"]["application/json"]["schema"] == error_ref
            # FastAPI's own 422 schema is not what the error handlers return.
            assert "422" not in operation["responses"]
