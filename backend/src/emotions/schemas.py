from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, JsonValue, ValidationInfo, field_validator

from src.shared.analysis import AnalysisParams
from src.shared.schemas import Page


class EmotionsRunParams(AnalysisParams):
    """The parameters of an emotions run: the dataset, and nothing else (ADR 0006)."""


class AuthorScores(BaseModel):
    """One author's mean scores over their posts."""

    author_id: str
    # None: the author has no population.
    population: str | None
    post_count: int
    # By the column names of the CSV and Excel downloads: emotion_<label>, ekman_<group>,
    # sentiment_<class> and polarity.
    scores: dict[str, float]


class PopulationScores(BaseModel):
    """One population's mean of its authors' scores, each author counted once."""

    # None: the group of authors without a population.
    population: str | None
    author_count: int
    scores: dict[str, float]


class ScoresSource(BaseModel):
    """How the scores of a response were computed, and what they are."""

    # The rules that turned post scores into these; ADR 0006, decision 10 and its addendum.
    aggregation_version: str
    # The run's models, their commits and everything else that produced the post scores.
    provenance: JsonValue
    note: str


class AuthorScoresPage(Page[AuthorScores], ScoresSource):
    """One page of an emotions run's authors, by population (none last), then author_id."""


class PopulationScoresList(ScoresSource):
    """Every population of an emotions run, by name, the authors without one last."""

    # Every post the run scored: of the populations its params chose, or of the whole dataset.
    post_count: int
    items: list[PopulationScores]


class Resolution(StrEnum):
    """The length of a period over time, in UTC; a week starts on Monday, a year on 1 January."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class PeriodParams(BaseModel):
    """The periods of a read over time, and an optional range of the posts' UTC dates."""

    resolution: Resolution
    # Inclusive; a period that the range cuts holds only the posts inside it.
    from_: date | None = Field(default=None, alias="from")
    to: date | None = None

    @field_validator("to")
    @classmethod
    def _not_before_from(cls, to: date | None, info: ValidationInfo) -> date | None:
        from_ = info.data.get("from_")
        if to is not None and from_ is not None and to < from_:
            raise ValueError("to must not be before from")
        return to


class PopulationPeriodScores(BaseModel):
    """One population's mean of its authors' scores in one period.

    Only the authors with a post in the period count, each once, with the mean of their
    posts in it.
    """

    # The first day of the period, in UTC.
    period_start: date
    population: str | None
    post_count: int
    author_count: int
    scores: dict[str, float]


class PopulationScoresOverTime(ScoresSource):
    """Every population in every period it has a post in, by period, then by population.

    The authors without a population come last in each period.
    """

    items: list[PopulationPeriodScores]
