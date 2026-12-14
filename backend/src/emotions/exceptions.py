from src.exceptions import AppError


class ModelUnavailableError(AppError):
    """A model's files are missing, or the model is not the one this code was written for."""

    status_code = 500
    code = "emotions_model_unavailable"
