from src.exceptions import AppError


class UnknownColumnError(AppError):
    """A column named in the user's mapping does not exist in the uploaded file."""

    status_code = 422
    code = "unknown_column"
