import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from src.exceptions import AppError
from src.shared.schemas import ErrorResponse, FieldError

logger = logging.getLogger(__name__)

# Fixed codes the frontend can branch on. Not derived from Python's reason phrases,
# which change between Python versions (3.13 renamed 413, 414, 416 and 422).
HTTP_ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "content_too_large",
    415: "unsupported_media_type",
    429: "too_many_requests",
}
UNKNOWN_HTTP_ERROR_CODE = "http_error"


def register_error_handlers(app: FastAPI) -> None:
    """Make every error the API returns an ``ErrorResponse``, so clients parse one shape."""
    # The decorator form, because add_exception_handler is typed for handlers that take
    # any Exception, not one narrowed to the class they handle.
    app.exception_handler(AppError)(handle_app_error)
    app.exception_handler(RequestValidationError)(handle_validation_error)
    # Starlette's base class, so 404 for unknown routes and 405 are covered too.
    app.exception_handler(HTTPException)(handle_http_exception)
    app.exception_handler(Exception)(handle_unexpected_error)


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
    # Starlette fills a missing detail from its table of known statuses, so detail is a
    # string except when the raiser passed structured data, which goes to details.
    structured = isinstance(exc.detail, dict | list)
    body = ErrorResponse(
        code=HTTP_ERROR_CODES.get(exc.status_code, UNKNOWN_HTTP_ERROR_CODE),
        message=exc.detail if exc.detail and not structured else "Request failed.",
        details=exc.detail if structured else None,
    )
    # Keeps headers such as Allow on a 405.
    return error_response(exc.status_code, body, exc.headers)


def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # The client gets a fixed message, so nothing internal leaks; the log has the rest.
    # exc_info is passed explicitly: this sync handler runs in a worker thread, where
    # logger.exception() would find no active exception and log no traceback.
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    body = ErrorResponse(code="internal_error", message="Something went wrong.")
    return error_response(HTTPStatus.INTERNAL_SERVER_ERROR, body)


def error_response(
    status_code: int, body: ErrorResponse, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body.model_dump(), headers=headers)
