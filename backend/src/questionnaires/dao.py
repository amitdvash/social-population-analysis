from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

import duckdb
import pyarrow as pa

from src.clients import duckdb as duckdb_client
from src.clients.duckdb import quote_literal
from src.questionnaires.constants import AnswerStatus
from src.questionnaires.types import Questionnaire

# One row per author: a valid reply has an answer or NA for every item, and any other
# author has the same status on every item.
_OUTCOMES = f"""
    SELECT
        author_id,
        CASE
            WHEN bool_or(status IN (
                '{AnswerStatus.ANSWERED}', '{AnswerStatus.INSUFFICIENT_EVIDENCE}'
            )) THEN 'scored'
            ELSE any_value(status)
        END AS outcome
    FROM answers
    GROUP BY author_id
"""
# One row per author and trait. Every author has a row for every item, so count(*) is the
# number of items the trait has.
_TRAIT_SCORES = """
    SELECT
        author_id,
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

    def count_answers(self) -> dict[tuple[str, str], int]:
        """Return the number of authors per item and answer: a score, or a status without one."""
        rows = self._conn.execute(
            """
            SELECT item_id, coalesce(score::VARCHAR, status) AS answer, count(*)
            FROM answers
            GROUP BY item_id, answer
            """
        ).fetchall()
        return {(item_id, answer): count for item_id, answer, count in rows}

    def list_authors(
        self, page: int, page_size: int
    ) -> list[tuple[str, str, dict[str, float | None]]]:
        """Return one page of authors by id, each with its outcome and score per trait."""
        return self._conn.execute(
            f"""
            WITH page AS (
                SELECT * FROM ({_OUTCOMES}) ORDER BY author_id LIMIT ? OFFSET ?
            )
            SELECT author_id, any_value(outcome), map_from_entries(list((trait, trait_score)))
            FROM page JOIN ({_TRAIT_SCORES}) USING (author_id)
            GROUP BY author_id
            ORDER BY author_id
            """,
            [page_size, (page - 1) * page_size],
        ).fetchall()


@contextmanager
def open_results(run_dir: Path, questionnaire: Questionnaire) -> Iterator[QuestionnaireResultDAO]:
    """Load a run's answers once, for any number of queries on them."""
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
    parts = quote_literal(str(run_dir / "part-*.parquet"))
    with duckdb_client.connection() as conn:
        conn.register("items", items)
        conn.execute(f"CREATE TEMP TABLE answers AS SELECT * FROM read_parquet({parts})")
        yield QuestionnaireResultDAO(conn)
