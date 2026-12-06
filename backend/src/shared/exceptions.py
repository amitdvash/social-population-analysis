from src.exceptions import AppError


class RunConfigChangedError(AppError):
    """A run cannot resume: what its results depend on changed since it started."""

    status_code = 409
    code = "run_config_changed"

    def __init__(self) -> None:
        super().__init__(
            "The analysis settings changed since this run started, so it can't be resumed. "
            "Start a new run."
        )
