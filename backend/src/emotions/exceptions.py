from src.exceptions import AppError


class SameRunActiveError(AppError):
    """An emotions run with the same params is queued or running, so a new one would repeat it."""

    status_code = 409
    code = "same_run_active"

    def __init__(self, run_id: int) -> None:
        super().__init__(
            f"An identical emotion run is already queued or running: run #{run_id}. Open it to "
            "follow it, or cancel it to start again; another dataset or other authors start a "
            "new run.",
            details={"run_id": run_id},
        )


class NonFiniteScoreError(AppError):
    """A model gave a post a NaN or infinite score, so the batch is not saved."""

    status_code = 500
    code = "emotions_non_finite_score"

    def __init__(self) -> None:
        super().__init__(
            "An emotion model gave a post an invalid score, so the run stopped and saved "
            "nothing of that batch. Contact an administrator."
        )


class ModelUnavailableError(AppError):
    """A model's files are missing, or the model is not the one this code was written for.

    The message is shown to the researcher, so what is wrong is logged, not put in it.
    """

    status_code = 500
    code = "emotions_model_unavailable"

    def __init__(self) -> None:
        super().__init__(
            "The emotion models are not installed correctly on the server. "
            "Contact an administrator."
        )


class ModelDownloadError(AppError):
    """The setup job could not download or verify a model file; only admins see it."""

    status_code = 502
    code = "emotions_model_download_failed"
