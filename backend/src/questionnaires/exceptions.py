from src.exceptions import AppError


class QuestionnaireNotFoundError(AppError):
    """No questionnaire definition has this id."""

    status_code = 404
    code = "questionnaire_not_found"

    def __init__(self) -> None:
        super().__init__("Questionnaire not found.")


class InvalidResponseError(Exception):
    """The LLM's reply does not answer the questionnaire; never shown to users."""
