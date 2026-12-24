from src.exceptions import AppError


class SameRunActiveError(AppError):
    """An emotions run with the same params is queued or running, so a new one would repeat it."""

    status_code = 409
    code = "same_run_active"

    def __init__(self, run_id: int) -> None:
        super().__init__(
            f"An identical emotion run is already active: run #{run_id}. Open it to follow its "
            "progress, or change the dataset or the authors to start another.",
            details={"run_id": run_id},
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
