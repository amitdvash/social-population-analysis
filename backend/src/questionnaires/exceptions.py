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


class ResultsNotReadyError(AppError):
    """The run has not succeeded, so its results are missing or partial."""

    status_code = 409
    code = "results_not_ready"

    def __init__(self) -> None:
        super().__init__("This run has no results yet. They are available once it succeeds.")


class QuestionnaireVersionChangedError(AppError):
    """The scoring key on disk is not the one of the version the run used."""

    status_code = 409
    code = "questionnaire_version_changed"

    def __init__(self) -> None:
        super().__init__(
            "The questionnaire changed since this run, so its scores can't be computed. "
            "Start a new run."
        )


class InvalidResponseError(Exception):
    """The LLM's reply does not answer the questionnaire; never shown to users."""
