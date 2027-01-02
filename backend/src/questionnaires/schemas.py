from enum import StrEnum
from typing import ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from src.clients.llm.types import ModelPrice, ReasoningLevel
from src.shared.analysis import AnalysisParams


class TextSize(StrEnum):
    """How much of each author's text a run sends to the LLM."""

    STANDARD = "standard"
    LONG = "long"


class TextLimitOut(BaseModel):
    """What one ``TextSize`` allows for one author."""

    # Bytes, not characters: Hebrew takes about four times as many tokens per character as
    # English, and the LLM refuses a prompt longer than its context window.
    max_posts_bytes: int
    # About as many tweets as fit in the bytes; more would be dropped without notice.
    max_posts_per_author: int


TEXT_LIMITS = {
    # Fits in the context of a small local model, and in the free minute of an outside provider.
    TextSize.STANDARD: TextLimitOut(max_posts_bytes=12_000, max_posts_per_author=80),
    TextSize.LONG: TextLimitOut(max_posts_bytes=48_000, max_posts_per_author=320),
}
DEFAULT_POSTS_PER_AUTHOR = 20
# Leaves out only authors with very little text; the user can change it for each run.
DEFAULT_MIN_WORDS = 30
# About as many Hebrew words as fit in the standard text; more would leave everyone out. The same
# with long text, since a minimum is there to leave out authors with little text.
MAX_MIN_WORDS = 1000
# What every run required before the user could choose.
MIN_WORDS_BEFORE_CHOICE = 100


class QuestionnaireRunParams(AnalysisParams):
    """What one questionnaire run depends on; stored with its job."""

    omitted_when_unset: ClassVar[tuple[str, ...]] = (
        *AnalysisParams.omitted_when_unset,
        "model_label",
        "min_words",
        "reasoning",
        "text_per_author",
    )

    # Names a definition file, so the pattern also keeps the path inside its folder.
    questionnaire_id: str = Field(pattern=r"^[a-z0-9_]+$")
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    # The model's name for people. The server sets it when the run starts, whatever was sent, so the
    # run keeps it when the model leaves every list.
    model_label: str | None = None
    # None: low where the model takes it, and otherwise the model's own default.
    reasoning: ReasoningLevel | None = None
    # None, as in runs from before the choice: standard.
    text_per_author: TextSize | None = None
    # At most what the text size allows.
    posts_per_author: int = Field(
        default=DEFAULT_POSTS_PER_AUTHOR,
        ge=1,
        le=max(limit.max_posts_per_author for limit in TEXT_LIMITS.values()),
    )
    # An author is not sent to the LLM when the posts it would get have fewer words together. Set
    # when the run is queued, so None, left out of the params, marks a run from before the choice.
    min_words: int | None = Field(default=None, ge=1, le=MAX_MIN_WORDS)

    @property
    def required_words(self) -> int:
        return MIN_WORDS_BEFORE_CHOICE if self.min_words is None else self.min_words

    @property
    def max_posts_bytes(self) -> int:
        return TEXT_LIMITS[self.text_per_author or TextSize.STANDARD].max_posts_bytes

    @model_validator(mode="after")
    def _posts_fit_the_text(self) -> Self:
        size = self.text_per_author or TextSize.STANDARD
        most = TEXT_LIMITS[size].max_posts_per_author
        if self.posts_per_author > most:
            raise ValueError(f"with {size} text, posts_per_author may be at most {most}")
        return self


class RunLimitsOut(BaseModel):
    """What the run form may offer."""

    default_posts_per_author: int = DEFAULT_POSTS_PER_AUTHOR
    text_limits: dict[TextSize, TextLimitOut] = TEXT_LIMITS
    default_min_words: int = DEFAULT_MIN_WORDS
    max_min_words: int = MAX_MIN_WORDS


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


class ReasoningLevelOut(BaseModel):
    level: ReasoningLevel
    # The most tokens the reasoning and the reply may take together, for one author.
    max_reply_tokens: int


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
    # As in ``OfferedModel``.
    is_tested: bool
    # Why the user cannot run the model now: "missing_key" is theirs to fix in Settings, and
    # "not_ready" may pass by itself. None when it is ready, like the reason in words.
    unavailable_code: Literal["missing_key", "not_ready"] | None
    unavailable_reason: str | None
    # Lowest first. Without "low", a run that names no level gets the model's own default. None
    # when it is not known: the provider did not say, or the user has no key for it.
    reasoning_levels: list[ReasoningLevelOut] | None = None
    text_sizes: list[TextSize] = [TextSize.STANDARD]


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
