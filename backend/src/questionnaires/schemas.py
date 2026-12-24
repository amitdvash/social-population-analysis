from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from src.shared.analysis import AnalysisParams

DEFAULT_POSTS_PER_AUTHOR = 20
# About as many tweets as fit in MAX_POSTS_BYTES; more would be dropped without notice.
MAX_POSTS_PER_AUTHOR = 80


class QuestionnaireRunParams(AnalysisParams):
    """What one questionnaire run depends on; stored with its job."""

    # Names a definition file, so the pattern also keeps the path inside its folder.
    questionnaire_id: str = Field(pattern=r"^[a-z0-9_]+$")
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    posts_per_author: int = Field(default=DEFAULT_POSTS_PER_AUTHOR, ge=1, le=MAX_POSTS_PER_AUTHOR)


class RunLimitsOut(BaseModel):
    """What the run form may offer."""

    default_posts_per_author: int = DEFAULT_POSTS_PER_AUTHOR
    max_posts_per_author: int = MAX_POSTS_PER_AUTHOR


class QuestionnaireItemOut(BaseModel):
    """A statement without its scoring key."""

    model_config = ConfigDict(from_attributes=True)

    item_id: str
    text: str


class QuestionnaireOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    questionnaire_id: str
    version: int
    title: str
    language: str
    # Each allowed score and its label.
    scale: dict[int, str]
    items: list[QuestionnaireItemOut]
    traits: list[str]


class ModelOut(BaseModel):
    provider: str
    model: str
    label: str
    # The run form warns about this before the run starts.
    sends_posts_out: bool
    # Why no run can use the model now; None when it is ready.
    unavailable_reason: str | None


# "scored" means at least one item has an answer, and "insufficient_evidence" that the LLM
# answered NA to every item.
AuthorOutcome = Literal[
    "scored",
    "insufficient_evidence",
    "not_enough_data",
    "invalid_response",
    "posts_too_long",
    "timed_out",
]


class TraitSummary(BaseModel):
    name: str
    # Authors who have a score for this trait.
    authors: int
    mean: float | None
    # Sample standard deviation, so None for fewer than two authors.
    std: float | None


class ItemSummary(BaseModel):
    item_id: str
    text: str
    # Authors per score as answered, before reversing, and per status without a score.
    counts: dict[str, int]


class AuthorsSummary(BaseModel):
    authors_total: int
    authors_by_outcome: dict[AuthorOutcome, int]
    traits: list[TraitSummary]
    items: list[ItemSummary]


class PopulationSummary(AuthorsSummary):
    # None for the authors without a population.
    name: str | None


class RunSummaryOut(AuthorsSummary):
    """Scores are research estimates of traits in text, never a diagnosis."""

    job_id: int
    params: dict[str, JsonValue]
    # As it was when the run started.
    questionnaire: QuestionnaireOut
    provenance: dict[str, JsonValue]
    # By name; empty when the dataset has no populations.
    populations: list[PopulationSummary]


class AuthorScoresOut(BaseModel):
    """One author's research estimates, never a diagnosis."""

    author_id: str
    population: str | None
    outcome: AuthorOutcome
    # None for a trait with fewer than half of its items answered.
    scores: dict[str, float | None]
