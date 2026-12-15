from pydantic import BaseModel, JsonValue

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

    # The rules that turned post scores into these; ADR 0006, decision 10.
    aggregation_version: str
    # The run's models, their commits and everything else that produced the post scores.
    provenance: JsonValue
    note: str


class AuthorScoresPage(Page[AuthorScores], ScoresSource):
    """One page of an emotions run's authors, by population (none last), then author_id."""


class PopulationScoresList(ScoresSource):
    """Every population of an emotions run, by name, the authors without one last."""

    items: list[PopulationScores]
