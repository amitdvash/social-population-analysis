from fastapi.testclient import TestClient

from src.exceptions import AppError
from src.main import create_app


class ProjectNameTakenError(AppError):
    status_code = 409
    code = "project_name_taken"


def test_app_error_becomes_error_response_with_its_status_and_code() -> None:
    app = create_app()

    @app.get("/raises")
    def raises() -> None:
        raise ProjectNameTakenError("A project with this name already exists.")

    response = TestClient(app).get("/raises")

    assert response.status_code == 409
    assert response.json() == {
        "code": "project_name_taken",
        "message": "A project with this name already exists.",
    }
