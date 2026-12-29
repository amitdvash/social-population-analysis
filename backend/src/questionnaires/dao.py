from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, NamedTuple

import duckdb
import pyarrow as pa

from src.clients import duckdb as duckdb_client
from src.clients.duckdb import quote_literal
from src.questionnaires.constants import AnswerStatus
from src.questionnaires.types import Questionnaire

# One row per author: an author without any answer has the same status on every item.
_OUTCOMES = f"""
    SELECT
        author_id,
        any_value(population) AS population,
        CASE
            WHEN bool_or(status = '{AnswerStatus.ANSWERED}') THEN 'scored'
            ELSE any_value(status)
        END AS outcome,
        any_value(provider) AS provider
    FROM answers
    GROUP BY author_id
"""
# One row per author and trait. Every author has a row for every item, so count(*) is the
# number of items the trait has.
_TRAIT_SCORES = """
    SELECT
        author_id,
        any_value(population) AS population,
        trait,
        CASE WHEN 2 * count(score) >= count(*) THEN
            avg(CASE WHEN is_reverse THEN score_sum - score ELSE score END)
        END AS trait_score
    FROM answers JOIN items USING (item_id)
    GROUP BY author_id, trait
"""


class TraitStatistics(NamedTuple):
    """A trait's scores over the authors who have one."""

    authors: int
    mean: float | None
    std: float | None


class AuthorScores(NamedTuple):
    author_id: str
    population: str | None
    outcome: str
    # By its registered name; None if the author's posts were not sent, or it was not recorded.
    provider: str | None
    scores: dict[str, float | None]


class QuestionnaireResultDAO:
    """Scores the saved answers of one run; opened by ``open_results``.

    Scores are computed here and not saved, so a change in scoring needs no new run.
    """

    def __init__(self, conn: duckdb.DuckDBPyConnection) -> None:
        self._conn = conn

    def count_authors_by_outcome(self) -> dict[str, int]:
        return dict(
            self._conn.execute(
                f"SELECT outcome, count(*) FROM ({_OUTCOMES}) GROUP BY outcome"
            ).fetchall()
        )

    def summarize_traits(self) -> dict[str, TraitStatistics]:
        rows = self._conn.execute(
            f"""
            SELECT trait, count(trait_score), avg(trait_score), stddev_samp(trait_score)
            FROM ({_TRAIT_SCORES})
            GROUP BY trait
            """
        ).fetchall()
        return {trait: TraitStatistics(*statistics) for trait, *statistics in rows}

    def count_outcomes_by_population(self) -> dict[str | None, dict[str, int]]:
        """Return the number of authors per outcome in each population, ordered by its name.

        The authors without a population are last, under None.
        """
        rows = self._conn.execute(
            f"""
            SELECT population, outcome, count(*)
            FROM ({_OUTCOMES})
            GROUP BY population, outcome
            ORDER BY population NULLS LAST
            """
        ).fetchall()
        counts: dict[str | None, dict[str, int]] = {}
        for population, outcome, count in rows:
            counts.setdefault(population, {})[outcome] = count
        return counts

    def summarize_traits_by_population(self) -> dict[str | None, dict[str, TraitStatistics]]:
        rows = self._conn.execute(
            f"""
            SELECT
                population, trait,
                count(trait_score), avg(trait_score), stddev_samp(trait_score)
            FROM ({_TRAIT_SCORES})
            GROUP BY population, trait
            """
        ).fetchall()
        traits: dict[str | None, dict[str, TraitStatistics]] = {}
        for population, trait, *statistics in rows:
            traits.setdefault(population, {})[trait] = TraitStatistics(*statistics)
        return traits

    def count_answers_by_population(self) -> dict[str | None, Counter[tuple[str, str]]]:
        """Return the number of authors per item and answer: a score, or a status without one."""
        rows = self._conn.execute(
            """
            SELECT population, item_id, coalesce(score::VARCHAR, status) AS answer, count(*)
            FROM answers
            GROUP BY population, item_id, answer
            """
        ).fetchall()
        answers: dict[str | None, Counter[tuple[str, str]]] = {}
        for population, item_id, answer, count in rows:
            answers.setdefault(population, Counter())[item_id, answer] = count
        return answers

    def list_reported_models(self) -> list[str]:
        """Return the model names the provider reported, by name."""
        return self._list_distinct("model_reported")

    def list_providers(self) -> list[str]:
        """Return the registered names of the providers asked, by name."""
        return self._list_distinct("provider")

    def _list_distinct(self, column: Literal["model_reported", "provider"]) -> list[str]:
        rows = self._conn.execute(
            f"SELECT DISTINCT {column} FROM answers WHERE {column} IS NOT NULL ORDER BY {column}"
        ).fetchall()
        return [name for (name,) in rows]

    def list_authors(self, limit: int | None = None, offset: int = 0) -> list[AuthorScores]:
        """Return the authors by id, each with its score per trait; all of them by default."""
        rows = self._conn.execute(
            f"""
            WITH page AS (
                SELECT * FROM ({_OUTCOMES}) ORDER BY author_id LIMIT ? OFFSET ?
            )
            SELECT
                author_id,
                any_value(page.population),
                any_value(outcome),
                any_value(page.provider),
                map_from_entries(list((trait, trait_score)))
            FROM page JOIN ({_TRAIT_SCORES}) USING (author_id)
            GROUP BY author_id
            ORDER BY author_id
            """,
            [limit, offset],
        ).fetchall()
        return [AuthorScores(*row) for row in rows]


@contextmanager
def open_results(
    run_dir: Path, questionnaire: Questionnaire, populations: Mapping[str, str]
) -> Iterator[QuestionnaireResultDAO]:
    """Load a run's answers once, for any number of queries on them.

    Args:
        populations: ``author_id`` to population, as ``ParquetDAO.read_populations`` returns it.
    """
    lowest, highest = min(questionnaire.scale), max(questionnaire.scale)
    items = pa.Table.from_pylist(
        [
            {
                "item_id": item.item_id,
                "trait": item.trait,
                "is_reverse": item.direction == "reverse",
                # A reverse score is lowest + highest - score.
                "score_sum": lowest + highest,
            }
            for item in questionnaire.items
        ]
    )
    authors = pa.table(
        {
            "author_id": pa.array(populations.keys(), pa.string()),
            "population": pa.array(populations.values(), pa.string()),
        }
    )
    parts = quote_literal(str(run_dir / "part-*.parquet"))
    with duckdb_client.connection() as conn:
        conn.register("items", items)
        conn.register("authors", authors)
        conn.execute(
            f"""
            CREATE TEMP TABLE answers AS
            SELECT author_id, item_id, status, score, provider, model_reported, population
            -- Runs of module version 1 have neither of these columns: the empty table adds them.
            FROM (
                SELECT * EXCLUDE (post_ids) FROM read_parquet({parts})
                UNION ALL BY NAME
                SELECT NULL::VARCHAR AS provider, NULL::VARCHAR AS model_reported WHERE false
            ) LEFT JOIN authors USING (author_id)
            """
        )
        yield QuestionnaireResultDAO(conn)
