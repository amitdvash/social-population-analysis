from typing import Any

from pydantic import JsonValue


class AppError(Exception):
    """Base class for domain errors; the global handler maps them to HTTP responses.

    Subclasses set ``status_code`` and a stable ``code`` the frontend can branch on. A
    subclass without ``code`` is a ``TypeError`` when its module is imported, so the
    mistake fails every test run instead of the first request that raises it. The
    message and ``details`` are returned to the client, so they must be safe to show.
    """

    status_code: int = 500
    code: str

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if not hasattr(cls, "code"):
            raise TypeError(f"{cls.__name__} must set `code`, the error code clients see")

    def __init__(self, message: str, details: JsonValue | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class RunStoppingError(AppError):
    """Base class for errors a person must act on before a run can go on, e.g. a used-up quota.

    The run stops instead of failing: its results stay, the user sees the message, and it can be
    resumed right away. Subclasses set their own ``code``.
    """

    status_code = 409
    code = "run_stopped"
