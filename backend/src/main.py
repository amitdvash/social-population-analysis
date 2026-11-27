import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.accounts.router import router as auth_router
from src.exceptions import AppError
from src.shared.schemas import ErrorResponse

# Uvicorn configures only its own loggers; without this the app's INFO logs (logins,
# password changes) would be dropped.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    """Build and return the FastAPI application."""
    app = FastAPI(title="Social Population Analysis")

    @app.exception_handler(AppError)
    def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        body = ErrorResponse(code=exc.code, message=exc.message)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    app.include_router(auth_router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
