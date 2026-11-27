class AppError(Exception):
    """Base class for domain errors; the global handler maps them to HTTP responses.

    Subclasses set ``status_code`` and a stable ``code`` the frontend can branch on. The
    exception message is returned to the client, so it must be safe to show.
    """

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
