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


class Weighting(StrEnum):
    """How a population's score weighs its authors' posts (ADR 0006, decision 10)."""

    # The mean of its authors' means, each author counted once.
    AUTHOR = "author"
    # The mean of its posts, each post counted once, so an author with more posts weighs more.
    POST = "post"


class PopulationScores(BaseModel):
    """One population's mean scores, weighted as the response says."""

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


class WeightedScoresSource(ScoresSource):
    """How population scores were computed, with the weighting of their posts."""

    weighting: Weighting


class AuthorScoresPage(Page[AuthorScores], ScoresSource):
    """One page of an emotions run's authors, by population (none last), then author_id."""


class PopulationScoresList(WeightedScoresSource):
    """Every population of an emotions run, by name, the authors without one last."""

    # Every post the run scored: of the populations its params chose, or of the whole dataset.
    post_count: int
    items: list[PopulationScores]


class PostDays(BaseModel):
    """The UTC dates of an emotions run's first and last scored post; None for a run without posts.

    Apart from the scores, so a page reads them once per run, not on every weighting switch.
    """

    first_post_day: date | None
    last_post_day: date | None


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
    """One population's mean scores in one period, weighted as the response says.

    Only the posts in the period count: by author, each author with a post in it once, with
    the mean of their posts in it; by post, each of its posts once.
    """

    # The first day of the period, in UTC.
    period_start: date
    population: str | None
    post_count: int
    author_count: int
    scores: dict[str, float]


class PopulationScoresOverTime(WeightedScoresSource):
    """Every population in every period it has a post in, by period, then by population.

    The authors without a population come last in each period.
    """

    items: list[PopulationPeriodScores]
