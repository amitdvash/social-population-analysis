from fastapi import FastAPI

from src.accounts.router import admin_router as admin_users_router
from src.accounts.router import router as auth_router
from src.datasets.router import router as datasets_router
from src.error_handlers import register_error_handlers
from src.jobs.router import router as jobs_router
from src.logging_setup import configure_logging
from src.projects.router import router as projects_router
from src.shared.schemas import ErrorResponse

configure_logging()


def create_app() -> FastAPI:
    """Build and return the FastAPI application."""
    # Every error the API returns is an ErrorResponse (see error_handlers), so the
    # OpenAPI says so, and the frontend's generated types have it.
    app = FastAPI(
        title="Social Population Analysis",
        responses={"default": {"model": ErrorResponse, "description": "Error"}},
    )
    register_error_handlers(app)
    app.include_router(auth_router)
    app.include_router(admin_users_router)
    app.include_router(projects_router)
    app.include_router(jobs_router)
    app.include_router(datasets_router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
