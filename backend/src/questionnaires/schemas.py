from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from src.accounts.constants import LLM_PROVIDER_MAX_LENGTH
from src.clients.llm.listed import MODEL_NAME_MAX_LENGTH
from src.clients.llm.types import ModelPrice
from src.shared.analysis import AnalysisParams

DEFAULT_POSTS_PER_AUTHOR = 20
# About as many tweets as fit in MAX_POSTS_BYTES; more would be dropped without notice.
MAX_POSTS_PER_AUTHOR = 80


class QuestionnaireRunParams(AnalysisParams):
    """What one questionnaire run depends on; stored with its job."""

    omitted_when_unset: ClassVar[tuple[str, ...]] = (
        *AnalysisParams.omitted_when_unset,
        "model_label",
    )

    # Names a definition file, so the pattern also keeps the path inside its folder.
    questionnaire_id: str = Field(pattern=r"^[a-z0-9_]+$")
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    # The model's name for people. The server sets it when the run starts, whatever was sent, so the
    # run keeps it when the model leaves every list.
    model_label: str | None = None
    posts_per_author: int = Field(default=DEFAULT_POSTS_PER_AUTHOR, ge=1, le=MAX_POSTS_PER_AUTHOR)


class RunLimitsOut(BaseModel):
    """What the run form may offer."""

    default_posts_per_author: int = DEFAULT_POSTS_PER_AUTHOR
    max_posts_per_author: int = MAX_POSTS_PER_AUTHOR
    # Whether some outside provider is allowed, so users can add its models.
    can_add_models: bool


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
    provider_label: str
    model: str
    # The same for one model at every provider; a local model has its own.
    model_id: str
    label: str
    price: ModelPrice
    # About what the provider allows one free account; None when it has no such limit.
    free_requests_per_day: int | None
    free_tokens_per_day: int | None
    # The run form warns about this before the run starts.
    sends_posts_out: bool
    # Whether the user added it. It is not recommended, so nobody tested it here: it may not return
    # the format a run needs, and the quality of its scores is unknown.
    is_added: bool
    # Why the user cannot run the model now: "missing_key" is theirs to fix in Settings, and
    # "not_ready" may pass by itself. None when it is ready, like the reason in words.
    unavailable_code: Literal["missing_key", "not_ready"] | None
    unavailable_reason: str | None


class ListedModelOut(BaseModel):
    """A model the user may add, as its provider lists it now."""

    model_config = ConfigDict(from_attributes=True)

    model: str
    label: str
    price: ModelPrice
    # In USD for a million tokens, from the company that asks least; None when not reported.
    input_price: float | None
    output_price: float | None
    context_tokens: int


class ModelListOut(BaseModel):
    """One allowed provider's models, or why they could not be listed."""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_label: str
    # Who may store the posts or train on them, in words for users.
    posts_policy: str | None
    models: list[ListedModelOut]
    # As in ModelOut.
    unavailable_code: Literal["missing_key", "not_ready"] | None
    unavailable_reason: str | None


class AddModelIn(BaseModel):
    provider: str = Field(max_length=LLM_PROVIDER_MAX_LENGTH)
    model: str = Field(max_length=MODEL_NAME_MAX_LENGTH)


# "scored" means at least one item has an answer, and "insufficient_evidence" that the LLM
# answered NA to every item.
AuthorOutcome = Literal[
    "scored",
    "insufficient_evidence",
    "not_enough_data",
    "invalid_response",
    "posts_too_long",
    "timed_out",
    "posts_refused",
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
    # The providers asked, as users see them, by name: a resume may change the provider. Empty for
    # a run from before they were saved, or if no author's posts were sent.
    providers: list[str]
    # The model names the provider's answers gave, by name. Empty for a run from before they
    # were saved, or if it gave none.
    models_reported: list[str]
    # By name; empty when the dataset has no populations.
    populations: list[PopulationSummary]


class AuthorScoresOut(BaseModel):
    """One author's research estimates, never a diagnosis."""

    author_id: str
    population: str | None
    outcome: AuthorOutcome
    # None for a trait with fewer than half of its items answered.
    scores: dict[str, float | None]
