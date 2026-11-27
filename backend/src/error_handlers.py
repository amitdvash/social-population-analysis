from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from src.exceptions import AppError
from src.shared.schemas import ErrorResponse, FieldError


def register_error_handlers(app: FastAPI) -> None:
    """Make every error the API returns an ``ErrorResponse``, so clients parse one shape."""
    # The decorator form, because add_exception_handler is typed for handlers that take
    # any Exception, not one narrowed to the class they handle.
    app.exception_handler(AppError)(handle_app_error)
    app.exception_handler(RequestValidationError)(handle_validation_error)
    # Starlette's base class, so 404 for unknown routes and 405 are covered too.
    app.exception_handler(HTTPException)(handle_http_exception)


def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    body = ErrorResponse(code=exc.code, message=exc.message, details=exc.details)
    return error_response(exc.status_code, body)


def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Each error's "input" is left out on purpose: it echoes what the client sent,
    # which can be a password.
    fields = [
        FieldError(
            location=str(error["loc"][0]),
            field=".".join(str(part) for part in error["loc"][1:]),
            message=error["msg"],
        ).model_dump()
        for error in exc.errors()
    ]
    body = ErrorResponse(code="validation_error", message="Invalid request.", details=fields)
    return error_response(HTTPStatus.UNPROCESSABLE_ENTITY, body)


def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    phrase = HTTPStatus(exc.status_code).phrase
    body = ErrorResponse(
        code=phrase.lower().replace(" ", "_").replace("-", "_"),
        message=exc.detail if isinstance(exc.detail, str) else phrase,
    )
    # Keeps headers such as Allow on a 405.
    return error_response(exc.status_code, body, exc.headers)


def error_response(
    status_code: int, body: ErrorResponse, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body.model_dump(), headers=headers)
