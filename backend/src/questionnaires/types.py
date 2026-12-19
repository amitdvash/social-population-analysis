import re
from hashlib import sha256
from typing import Annotated, Literal, NamedTuple, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.questionnaires.constants import NO_ANSWER

# Scores are stored as int8.
ScaleValue = Annotated[int, Field(ge=-128, le=127)]


class Post(NamedTuple):
    """A post an author's scores may be based on."""

    post_id: str
    text: str


class QuestionnaireItem(BaseModel):
    """One statement and its scoring key."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: str = Field(min_length=1)
    trait: str = Field(min_length=1)
    direction: Literal["direct", "reverse"]
    text: str = Field(min_length=1)


class Questionnaire(BaseModel):
    """A questionnaire definition; a change to its content needs a new version."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    questionnaire_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    language: str
    title: str
    # Each allowed score and its label.
    scale: dict[ScaleValue, str] = Field(min_length=2)
    # Posts that reveal the author's own test results, which would leak the answer.
    exclude_posts_matching: re.Pattern[str] | None = None
    items: list[QuestionnaireItem] = Field(min_length=1)

    @property
    def traits(self) -> list[str]:
        """What the questionnaire measures, in the order of its items."""
        return list(dict.fromkeys(item.trait for item in self.items))

    @property
    def content_sha256(self) -> str:
        """Identifies the exact content, so an edit made without a new version is caught."""
        return sha256(self.model_dump_json().encode()).hexdigest()

    @property
    def scoring_sha256(self) -> str:
        """Identifies what saved answers mean and how they are scored.

        An edit to anything else, such as the title, leaves older runs readable.
        """
        scoring = self.model_dump_json(include={"scale", "items"})
        return sha256(scoring.encode()).hexdigest()

    @model_validator(mode="after")
    def _item_ids_are_unique(self) -> Self:
        if len({item.item_id for item in self.items}) != len(self.items):
            raise ValueError("questionnaire item ids must be unique")
        return self

    @model_validator(mode="after")
    def _labels_identify_scores(self) -> Self:
        # The LLM answers with a label, which is turned back into its score.
        if len({*self.scale.values(), NO_ANSWER}) != len(self.scale) + 1:
            raise ValueError(f"scale labels must be unique and not {NO_ANSWER!r}")
        return self
