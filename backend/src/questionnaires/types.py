from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class QuestionnaireItem(BaseModel):
    """One statement and its application-side scoring key."""

    model_config = ConfigDict(extra="forbid", strict=True)
    item_id: str = Field(min_length=1)
    trait: str = Field(min_length=1)
    direction: Literal["direct", "reverse"]
    text: str = Field(min_length=1)


class Questionnaire(BaseModel):
    """Versioned questionnaire definition loaded from JSON."""

    model_config = ConfigDict(extra="forbid", strict=True)
    questionnaire_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    language: str
    title: str
    scale: dict[str, str]
    items: list[QuestionnaireItem] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_definition(self) -> Self:
        """Require unique item identifiers and the supported 1-5 response scale."""
        identifiers = [item.item_id for item in self.items]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("Questionnaire item identifiers must be unique")
        if set(self.scale) != {"1", "2", "3", "4", "5"}:
            raise ValueError("The development questionnaire requires a 1-5 scale")
        return self


class ItemEstimate(BaseModel):
    """Model estimate of an author's response from sampled texts."""

    model_config = ConfigDict(extra="forbid", strict=True)
    item_id: str
    status: Literal["answered", "insufficient_evidence"]
    score: int | None = Field(ge=1, le=5)

    @model_validator(mode="after")
    def validate_score(self) -> Self:
        """Keep missing evidence distinct from a neutral response."""
        if (self.status == "answered") != (self.score is not None):
            raise ValueError("answered requires a score; insufficient_evidence requires null")
        return self


class ProviderResponse(BaseModel):
    """Structured provider response before matching it to the questionnaire."""

    model_config = ConfigDict(extra="forbid", strict=True)
    answers: list[ItemEstimate]


class TraitEstimate(BaseModel):
    """Demonstration trait average after applying the questionnaire scoring key."""

    trait: str
    model_estimated_score: float | None
    answered_items: int
    total_items: int


class AuthorEstimate(BaseModel):
    """Validated estimates for one author, with sampling and provider provenance."""

    run_id: str
    author_id: str
    questionnaire_id: str
    questionnaire_version: int
    prompt_version: str
    provider: str
    selected_post_ids: list[str]
    post_limit: int
    item_estimates: list[ItemEstimate]
    trait_estimates: list[TraitEstimate]
