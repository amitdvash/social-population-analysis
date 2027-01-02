import shutil

from fastapi import FastAPI, status

from src.accounts.router import admin_router as admin_users_router
from src.accounts.router import llm_keys_router, llm_models_router
from src.accounts.router import router as auth_router
from src.clients.llm.registry import check_configured_models
from src.config import settings
from src.datasets.router import router as datasets_router
from src.emotions.router import router as emotions_router
from src.error_handlers import register_error_handlers
from src.exceptions import AppError
from src.features.router import admin_router as admin_features_router
from src.features.router import router as features_router
from src.jobs.router import router as jobs_router
from src.logging_setup import configure_logging
from src.projects.router import router as projects_router
from src.questionnaires.router import router as questionnaires_router
from src.questionnaires.router import runs_router as questionnaire_runs_router
from src.shared.schemas import ErrorResponse
from src.updates.router import router as updates_router

configure_logging()

# Room for two maximum uploads of 10 GB each (docs/adr/dataset-upload.md).
MIN_FREE_DISK_BYTES = 20 * 1024**3


class DiskLowError(AppError):
    """Free space on the data disk is below MIN_FREE_DISK_BYTES."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "disk_low"


def create_app() -> FastAPI:
    """Build and return the FastAPI application."""
    check_configured_models()
    # Every error the API returns is an ErrorResponse (see error_handlers), so the
    # OpenAPI says so, and the frontend's generated types have it.
    app = FastAPI(
        title="Social Population Analysis",
        responses={"default": {"model": ErrorResponse, "description": "Error"}},
    )
    register_error_handlers(app)
    app.include_router(auth_router)
    app.include_router(admin_users_router)
    app.include_router(llm_keys_router)
    app.include_router(llm_models_router)
    app.include_router(features_router)
    app.include_router(admin_features_router)
    app.include_router(projects_router)
    app.include_router(jobs_router)
    app.include_router(datasets_router)
    app.include_router(questionnaires_router)
    app.include_router(questionnaire_runs_router)
    app.include_router(emotions_router)
    app.include_router(updates_router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # For the external uptime monitor (infra/README.md). Unauthenticated, so the
    # response never carries sizes or paths.
    @app.get(
        "/api/health/disk",
        responses={503: {"model": ErrorResponse, "description": "Free disk space is low"}},
    )
    def disk_health() -> dict[str, str]:
        if shutil.disk_usage(settings.data_dir).free < MIN_FREE_DISK_BYTES:
            raise DiskLowError("Free disk space is low.")
        return {"status": "ok"}

    return app


app = create_app()
