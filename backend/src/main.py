from fastapi import FastAPI

from src.error_handlers import register_error_handlers


def create_app() -> FastAPI:
    """Build and return the FastAPI application."""
    app = FastAPI(title="Social Population Analysis")
    register_error_handlers(app)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
