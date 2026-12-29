from src.exceptions import AppError


class QuestionnaireNotFoundError(AppError):
    """No questionnaire definition has this id."""

    status_code = 404
    code = "questionnaire_not_found"

    def __init__(self) -> None:
        super().__init__("Questionnaire not found.")


class LLMModelNotAllowedError(AppError):
    """The provider and model are not together among the installation's models."""

    status_code = 422
    code = "llm_model_not_allowed"

    def __init__(self) -> None:
        super().__init__("This model is not available. Choose one from the list.")


class InvalidResponseError(Exception):
    """The LLM's reply does not answer the questionnaire; never shown to users."""
