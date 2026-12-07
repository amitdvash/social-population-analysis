from pydantic import BaseModel, ConfigDict, Field


class QuestionnaireRunParams(BaseModel):
    """What one questionnaire run depends on; stored with its job."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: int
    # Names a definition file, so the pattern also keeps the path inside its folder.
    questionnaire_id: str = Field(pattern=r"^[a-z0-9_]+$")
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    posts_per_author: int = Field(default=20, ge=1, le=200)
