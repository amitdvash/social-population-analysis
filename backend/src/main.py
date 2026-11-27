import logging

from fastapi import FastAPI

from src.accounts.router import router as auth_router
from src.error_handlers import register_error_handlers

# Uvicorn configures only its own loggers; without this the app's INFO logs (logins,
# password changes) would be dropped.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    """Build and return the FastAPI application."""
    app = FastAPI(title="Social Population Analysis")
    register_error_handlers(app)
    app.include_router(auth_router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
