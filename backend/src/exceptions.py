from pydantic import JsonValue


class AppError(Exception):
    """Base class for domain errors; the global handler maps them to HTTP responses.

    Subclasses set ``status_code`` and a stable ``code`` the frontend can branch on;
    ``code`` has no default, so a subclass that forgets it fails the first time it is
    raised through the API. The message and ``details`` are returned to the client, so
    they must be safe to show.
    """

    status_code: int = 500
    code: str

    def __init__(self, message: str, details: JsonValue | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
