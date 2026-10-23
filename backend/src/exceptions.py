class AppError(Exception):
    """Base class for domain errors; the global handler maps them to HTTP responses."""

    status_code: int = 500
