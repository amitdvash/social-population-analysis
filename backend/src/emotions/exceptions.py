from src.exceptions import AppError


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
