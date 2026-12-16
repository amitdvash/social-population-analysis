"""DuckDB queries that turn an emotions run's post scores into author and population scores.

The rules are ADR 0006's decision 10, applied on read. DuckDB reads the part files and the
dataset's authors itself, so no query loads a whole run into Python.
"""

from collections.abc import Generator, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import duckdb
import pyarrow as pa

from src.clients import duckdb as duckdb_client
from src.clients.duckdb import quote_literal
from src.datasets.parquet_dao import ParquetDAO
from src.emotions.constants import (
    EKMAN_COLUMNS,
    EKMAN_MAPPING,
    EMOTION_COLUMNS,
    POLARITY_COLUMN,
    RESULT_SCHEMA,
    SCORE_COLUMNS,
    SENTIMENT_COLUMNS,
)

_SCORE_FIELDS = [pa.field(name, pa.float64()) for name in SCORE_COLUMNS]
AUTHOR_SCHEMA = pa.schema(
    [
        pa.field("author_id", pa.string()),
        pa.field("population", pa.string()),
        pa.field("post_count", pa.int64()),
        *_SCORE_FIELDS,
    ]
)
POPULATION_SCHEMA = pa.schema(
    [pa.field("population", pa.string()), pa.field("author_count", pa.int64()), *_SCORE_FIELDS]
)

# About 3 MB of an author table per streamed chunk.
_STREAM_ROWS = 10_000
_AUTHOR_ORDER = "population NULLS LAST, author_id"


def _post_scores() -> dict[str, str]:
    """The SQL expression of each score of one post, in double precision, by column."""
    scores = {name: f"{name}::DOUBLE" for name in (*EMOTION_COLUMNS, *SENTIMENT_COLUMNS)}
    for column, labels in zip(EKMAN_COLUMNS, EKMAN_MAPPING.values(), strict=True):
        # Within each post, before any mean: the mean of the maxima is not the max of the means.
        scores[column] = f"greatest({', '.join(scores[f'emotion_{label}'] for label in labels)})"
    scores[POLARITY_COLUMN] = f"{scores['sentiment_positive']} - {scores['sentiment_negative']}"
    return {name: scores[name] for name in SCORE_COLUMNS}


_POST_SCORES = ", ".join(f"{expression} AS {name}" for name, expression in _post_scores().items())
_MEANS = ", ".join(f"avg({name}) AS {name}" for name in SCORE_COLUMNS)


class EmotionScoresDAO:
    """Reads one emotions run's scores per author and per population.

    An author's score is the mean over their posts, a population's the mean over its
    authors, each counted once. Authors without a population, or every author of a dataset
    without a population column, are in the population None.
    """

    def __init__(self, part_files: Sequence[Path], dataset: ParquetDAO) -> None:
        self._part_files = part_files
        self._dataset = dataset

    def count_authors(self) -> int:
        """Return how many authors have a scored post."""
        with self._connect() as conn:
            return self._count_authors(conn)

    def read_author_page(self, offset: int, limit: int) -> tuple[pa.Table, int]:
        """Return up to limit authors from offset, and how many there are in all.

        By population (None last), then author_id.
        """
        with self._connect() as conn:
            # The total in the same query, so a page aggregates the run once.
            page = conn.sql(
                f"""
                SELECT *, count(*) OVER () AS total
                FROM author_scores
                ORDER BY {_AUTHOR_ORDER}
                LIMIT ? OFFSET ?
                """,
                params=[limit, offset],
            ).to_arrow_table()
            # A page past the end, or of a run without authors, has no row to read it from.
            total = page["total"][0].as_py() if page.num_rows else self._count_authors(conn)
        return page.drop_columns("total").cast(AUTHOR_SCHEMA), total

    def iter_author_scores(self) -> Generator[pa.Table]:
        """Yield every author, in read_author_page's order, in chunks.

        The connection opens at the first chunk and closes after the last, or when the
        iterator is closed or dropped.
        """
        with self._connect() as conn:
            reader = conn.sql(
                f"SELECT * FROM author_scores ORDER BY {_AUTHOR_ORDER}"
            ).to_arrow_reader(_STREAM_ROWS)
            for batch in reader:
                yield pa.Table.from_batches([batch]).cast(AUTHOR_SCHEMA)

    def read_population_scores(self) -> pa.Table:
        """Return every population with its authors' mean scores, by population, None last."""
        with self._connect() as conn:
            return (
                conn.sql(
                    f"""
                    SELECT population, count(*) AS author_count, {_MEANS}
                    FROM author_scores
                    GROUP BY population
                    ORDER BY population NULLS LAST
                    """
                )
                .to_arrow_table()
                .cast(POPULATION_SCHEMA)
            )

    @staticmethod
    def _count_authors(conn: duckdb.DuckDBPyConnection) -> int:
        row = conn.execute("SELECT count(DISTINCT author_id) FROM stored_results").fetchone()
        assert row is not None
        return int(row[0])

    @contextmanager
    def _connect(self) -> Iterator[duckdb.DuckDBPyConnection]:
        with duckdb_client.connection() as conn:
            if self._part_files:
                files = ", ".join(quote_literal(str(path)) for path in self._part_files)
                conn.execute(
                    f"CREATE TEMP VIEW stored_results AS SELECT * FROM read_parquet([{files}])"
                )
            else:
                # read_parquet refuses an empty list of files.
                conn.register("stored_results", RESULT_SCHEMA.empty_table())
            if self._dataset.has_population_column():
                authors = quote_literal(str(self._dataset.authors_path))
                populations = f"SELECT author_id, population FROM read_parquet({authors})"
            else:
                populations = (
                    "SELECT NULL::VARCHAR AS author_id, NULL::VARCHAR AS population WHERE false"
                )
            conn.execute(
                f"""
                CREATE TEMP VIEW author_scores AS
                SELECT scores.author_id, populations.population, scores.* EXCLUDE (author_id)
                FROM (
                    SELECT author_id, count(*) AS post_count, {_MEANS}
                    FROM (SELECT author_id, {_POST_SCORES} FROM stored_results)
                    GROUP BY author_id
                ) scores
                LEFT JOIN ({populations}) populations USING (author_id)
                """
            )
            yield conn
