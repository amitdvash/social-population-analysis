"""DuckDB queries that turn an emotions run's post scores into author and population scores.

The rules are ADR 0006's decision 10 and its addendum on periods, applied on read. DuckDB
reads the part files and the dataset's authors and posts itself, so no query loads a whole run
into Python. Also the Postgres lock that lets one emotions run start on a dataset at a time.
"""

from collections.abc import Generator, Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
from src.emotions.schemas import Resolution, Weighting

# The first key of the two-key advisory lock on starting emotions runs, the second being the
# dataset's id. No other code takes a two-key advisory lock, so it cannot collide.
_START_RUN_LOCK = 0x456D6F74  # "Emot"


def lock_run_start(session: Session, dataset_id: int) -> None:
    """Wait for, then hold until the transaction ends, the lock on starting a run on the dataset."""
    session.execute(select(func.pg_advisory_xact_lock(_START_RUN_LOCK, dataset_id)))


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
POPULATION_PERIOD_SCHEMA = pa.schema(
    [
        pa.field("period_start", pa.date32()),
        pa.field("population", pa.string()),
        pa.field("post_count", pa.int64()),
        pa.field("author_count", pa.int64()),
        *_SCORE_FIELDS,
    ]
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
# A population's mean over its authors' rows. By post, each author's mean is weighted by their
# post count: Σ n·m / Σ n is the mean of the posts themselves, as every post has every score.
_POPULATION_MEANS = {
    Weighting.AUTHOR: _MEANS,
    Weighting.POST: ", ".join(
        f"sum({name} * post_count) / sum(post_count) AS {name}" for name in SCORE_COLUMNS
    ),
}
# Read as UTC whatever the session's time zone, so every day and period is a UTC one, as
# created_at is stored.
_UTC_TIME = "timezone('UTC', posts.created_at)"


def _author_scores(results: str, keys: str) -> str:
    """Return the query of each author's post count and mean scores by keys, with the population.

    Args:
        results: A relation with the stored result columns and the keys.
        keys: The columns to group the posts by, author_id included.
    """
    return f"""
        SELECT {keys}, populations.population, scores.* EXCLUDE ({keys})
        FROM (
            SELECT {keys}, count(*) AS post_count, {_MEANS}
            FROM (SELECT {keys}, {_POST_SCORES} FROM {results})
            GROUP BY {keys}
        ) scores
        LEFT JOIN populations USING (author_id)
    """


class EmotionScoresDAO:
    """Reads one emotions run's scores per author and per population.

    An author's score is the mean over their posts. A population's is, by author, the mean
    over its authors, each counted once, or, by post, the mean over its posts. Authors without
    a population, or every author of a dataset without a population column, are in the
    population None.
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

    def read_population_scores(self, weighting: Weighting) -> tuple[pa.Table, int]:
        """Return every population with its mean scores, and the run's post count.

        By population, None last. The post count is every post the run scored, from the same
        read of the part files.
        """
        with self._connect() as conn:
            table = conn.sql(
                f"""
                SELECT population, count(*) AS author_count, sum(post_count) AS post_count,
                    {_POPULATION_MEANS[weighting]}
                FROM author_scores
                GROUP BY population
                ORDER BY population NULLS LAST
                """
            ).to_arrow_table()
        post_count = int(pc.sum(table["post_count"]).as_py() or 0)
        return table.drop_columns("post_count").cast(POPULATION_SCHEMA), post_count

    def read_post_days(self) -> tuple[date | None, date | None]:
        """Return the UTC dates of the first and last post the run scored, or None twice.

        Reads only the post ids of the part files and the ids and times of the posts.
        """
        with self._connect() as conn:
            row = conn.execute(
                f"""
                SELECT min({_UTC_TIME})::DATE, max({_UTC_TIME})::DATE
                FROM (SELECT post_id FROM stored_results)
                JOIN {self._post_times()} USING (post_id)
                """
            ).fetchone()
        assert row is not None
        return row[0], row[1]

    def read_population_scores_over_time(
        self,
        resolution: Resolution,
        first_day: date | None,
        last_day: date | None,
        weighting: Weighting,
    ) -> pa.Table:
        """Return every population in every period it has a post in.

        In a period, an author's score is the mean of their posts in it. A population's is, by
        author, the mean over its authors with a post in it, each counted once, or, by post,
        the mean of its posts in it. By period, then population, None last.

        Args:
            first_day: The first UTC date of the posts read, or None for the earliest post.
            last_day: The last UTC date of the posts read, or None for the latest post.
        """
        # date_trunc's week starts on Monday.
        dated_results = f"""
            (
                SELECT date_trunc($resolution, {_UTC_TIME})::DATE AS period_start, stored_results.*
                FROM stored_results
                JOIN {self._post_times()} USING (post_id)
                WHERE {_UTC_TIME}::DATE BETWEEN coalesce($first_day::DATE, '-infinity'::DATE)
                    AND coalesce($last_day::DATE, 'infinity'::DATE)
            )
        """
        with self._connect() as conn:
            return (
                conn.sql(
                    f"""
                    SELECT
                        period_start,
                        population,
                        sum(post_count)::BIGINT AS post_count,
                        count(*) AS author_count,
                        {_POPULATION_MEANS[weighting]}
                    FROM ({_author_scores(dated_results, "period_start, author_id")})
                    GROUP BY period_start, population
                    ORDER BY period_start, population NULLS LAST
                    """,
                    params={
                        "resolution": resolution.value,
                        "first_day": first_day,
                        "last_day": last_day,
                    },
                )
                .to_arrow_table()
                .cast(POPULATION_PERIOD_SCHEMA)
            )

    def _post_times(self) -> str:
        posts_path = quote_literal(str(self._dataset.posts_path))
        return f"(SELECT post_id, created_at FROM read_parquet({posts_path})) posts"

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
            conn.execute(f"CREATE TEMP VIEW populations AS {populations}")
            conn.execute(
                "CREATE TEMP VIEW author_scores AS " + _author_scores("stored_results", "author_id")
            )
            yield conn
