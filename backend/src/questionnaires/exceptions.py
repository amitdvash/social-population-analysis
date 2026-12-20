from src.exceptions import AppError


class QuestionnaireNotFoundError(AppError):
    """No questionnaire definition has this id."""

    status_code = 404
    code = "questionnaire_not_found"

    def __init__(self) -> None:
        super().__init__("Questionnaire not found.")


class LLMModelNotAllowedError(AppError):
    """The provider and model are not together on the list in ``settings.llm_models``."""

    status_code = 422
    code = "llm_model_not_allowed"

    def __init__(self) -> None:
        super().__init__("This model is not available. Choose one from the list.")


class LLMModelUnavailableError(AppError):
    """The model is on the list, but cannot answer now."""

    status_code = 503
    code = "llm_model_unavailable"

    def __init__(self, reason: str) -> None:
        super().__init__(f"{reason} Try again later.")


class InvalidResponseError(Exception):
    """The LLM's reply does not answer the questionnaire; never shown to users."""
