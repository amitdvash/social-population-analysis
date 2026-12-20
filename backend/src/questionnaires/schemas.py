from pydantic import Field

from src.shared.analysis import AnalysisParams


class QuestionnaireRunParams(AnalysisParams):
    """What one questionnaire run depends on; stored with its job."""

    # Names a definition file, so the pattern also keeps the path inside its folder.
    questionnaire_id: str = Field(pattern=r"^[a-z0-9_]+$")
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    # About as many tweets as fit in MAX_POSTS_BYTES; more would be dropped without notice.
    posts_per_author: int = Field(default=20, ge=1, le=80)
