from src.exceptions import AppError


class QuestionnaireError(AppError):
    """Invalid questionnaire input or provider output."""

    status_code = 422


class NoUsablePostsError(QuestionnaireError):
    """No eligible texts remain for the requested author."""
