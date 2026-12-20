from pathlib import Path

from src.questionnaires.exceptions import QuestionnaireNotFoundError
from src.questionnaires.types import Questionnaire

DEFINITIONS_DIR = Path(__file__).parent / "definitions"


def load_questionnaire(questionnaire_id: str) -> Questionnaire:
    """Return the questionnaire with this id.

    Raises:
        QuestionnaireNotFoundError: no definition has this id.
    """
    path = DEFINITIONS_DIR / f"{questionnaire_id}.json"
    if not path.is_file():
        raise QuestionnaireNotFoundError()
    return Questionnaire.model_validate_json(path.read_bytes())
