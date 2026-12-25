import math
from collections.abc import Iterable, Iterator, Sequence
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from src.clients import duckdb as duckdb_client
from src.clients.duckdb import quote_literal

DEFAULT_BATCH_SIZE = 1000
_POST_COLUMNS = (
    "post_seq",
    "post_id",
    "author_id",
    "author_seq",
    "text",
    "created_at",
    "lang",
    "metadata",
)
# Always returned so callers can identify each row and group posts by author.
_ALWAYS_SELECTED = frozenset({"post_seq", "author_seq"})


class ParquetDAO:
    """Read-only access to one ingested dataset's authors.parquet and posts.parquet.

    A streamed batch is a pa.Table that may hold more than one Arrow chunk. Read it as
    a whole table (column access, to_pylist()), never as table.to_batches()[0].

    Only posts are returned, never a join with authors; grouping posts by author is
    the pipeline's job. Posts stream in fixed-size batches ordered by post_seq (or by
    author_seq, post_seq for a subset of authors). Callers never see DuckDB, SQL, file
    paths or quoting — only dataset_dir and batch_size at construction. The exceptions
    are authors_path and posts_path, for a DuckDB query of another module that joins its
    own files with the dataset's authors or posts.

    Every read takes an optional columns list of canonical post column names; post_seq
    and author_seq are always included (so columns=[] returns just those two), columns
    come back in canonical order whatever order they were requested in, and None
    returns every column.
    """

    def __init__(self, dataset_dir: Path, batch_size: int = DEFAULT_BATCH_SIZE) -> None:
        if batch_size <= 0:
            raise ValueError(f"batch_size must be positive, got {batch_size}")
        self._dataset_dir = dataset_dir
        self._batch_size = batch_size

    @property
    def authors_path(self) -> Path:
        """The dataset's authors.parquet."""
        return self._dataset_dir / "authors.parquet"

    @property
    def posts_path(self) -> Path:
        """The dataset's posts.parquet."""
        return self._dataset_dir / "posts.parquet"

    def has_population_column(self) -> bool:
        """Whether authors.parquet has a population column.

        A dataset uploaded before authors.parquet had one does not.
        """
        return "population" in pq.read_schema(self.authors_path).names

    def num_batches(self, author_seqs: Sequence[int] | None = None) -> int:
        """Return how many batches cover posts.parquet, or the posts of author_seqs only."""
        path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        query = f"SELECT count(*) FROM read_parquet({path})"
        params: list[object] = []
        if author_seqs is not None:
            query += " WHERE author_seq IN (SELECT unnest(?::BIGINT[]))"
            params.append(list(author_seqs))
        with duckdb_client.connection() as conn:
            row = conn.execute(query, params).fetchone()
        assert row is not None
        total = int(row[0])
        return math.ceil(total / self._batch_size) if total else 0

    def iter_post_batches(
        self, *, columns: Sequence[str] | None = None
    ) -> Iterator[tuple[int, pa.Table]]:
        """Stream every post in batches of batch_size, ordered by post_seq.

        Returns:
            An iterator of (batch_index, batch) pairs, over one connection and one scan.
        """
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        query = f"""
            SELECT {_select_list(columns)}
            FROM read_parquet({posts_path})
            ORDER BY post_seq
        """
        # return, not yield from: a generator would only check columns on the first next().
        return self._stream(query, [])

    def iter_posts_for_authors(
        self, author_seqs: Sequence[int], *, columns: Sequence[str] | None = None
    ) -> Iterator[tuple[int, pa.Table]]:
        """Stream the posts of the given authors in batches, ordered by author_seq, post_seq."""
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        query = f"""
            SELECT {_select_list(columns)}
            FROM read_parquet({posts_path})
            WHERE author_seq IN (SELECT unnest(?::BIGINT[]))
            ORDER BY author_seq, post_seq
        """
        # return, not yield from: a generator would only check columns on the first next().
        return self._stream(query, [list(author_seqs)])

    def read_post_batch(
        self, batch_index: int, *, columns: Sequence[str] | None = None
    ) -> pa.Table:
        """Read one batch of posts by index; for retrying a single batch, not for full scans."""
        select_list = _select_list(columns)
        self._validate_batch_index(batch_index)
        start, end = self._batch_range(batch_index)
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        with duckdb_client.connection() as conn:
            return conn.sql(
                f"""
                SELECT {select_list}
                FROM read_parquet({posts_path})
                WHERE post_seq BETWEEN ? AND ?
                ORDER BY post_seq
                """,
                params=[start, end],
            ).to_arrow_table()

    def get_author_posts(
        self, author_seq: int, *, columns: Sequence[str] | None = None
    ) -> pa.Table:
        """Read every post belonging to one author, for retrying a single failed unit of work."""
        select_list = _select_list(columns)
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        with duckdb_client.connection() as conn:
            return conn.sql(
                f"""
                SELECT {select_list}
                FROM read_parquet({posts_path})
                WHERE author_seq = ?
                ORDER BY post_seq
                """,
                params=[author_seq],
            ).to_arrow_table()

    def read_populations(self) -> dict[str, str]:
        """Return the population of each author that has one, by author_id.

        Empty for a dataset uploaded before authors.parquet had a population column.
        """
        if not self.has_population_column():
            return {}
        authors_path = quote_literal(str(self.authors_path))
        with duckdb_client.connection() as conn:
            authors = conn.sql(f"SELECT * FROM read_parquet({authors_path})")
            known = authors.filter("population IS NOT NULL")
            return dict(known.project("author_id, population").fetchall())

    def list_author_populations(self) -> list[tuple[int, str | None]]:
        """Return (author_seq, population) of every author who kept a post, by author_seq.

        An author without posts has nothing to analyze, so a sample drawn from this list
        has as many authors as it asked for. The population is None for an author without
        one, and for every author of a dataset uploaded before authors.parquet had a
        population column.
        """
        authors_path = quote_literal(str(self.authors_path))
        population = "population" if self.has_population_column() else "NULL::VARCHAR"
        with duckdb_client.connection() as conn:
            return conn.execute(
                f"SELECT author_seq, {population} FROM read_parquet({authors_path}) "
                "WHERE num_posts > 0 ORDER BY author_seq"
            ).fetchall()

    def count_posts_by_month_and_population(self) -> list[tuple[date, str | None, int]]:
        """Return (first day of the month, population, posts) for every month with posts.

        The population is None for authors without one, and for every author of a
        dataset uploaded before authors.parquet had a population column.
        """
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        authors_path = quote_literal(str(self.authors_path))
        population = "a.population" if self.has_population_column() else "NULL"
        with duckdb_client.connection() as conn:
            return conn.execute(
                f"""
                SELECT
                    date_trunc('month', p.created_at)::DATE AS month,
                    {population}::VARCHAR AS population,
                    count(*)
                FROM read_parquet({posts_path}) p
                JOIN read_parquet({authors_path}) a USING (author_seq)
                GROUP BY ALL
                ORDER BY month, population NULLS LAST
                """
            ).fetchall()

    def count_authors_by_num_posts(self) -> list[tuple[int, int]]:
        """Return (posts written, authors who wrote that many) for every count that occurs."""
        authors_path = quote_literal(str(self._dataset_dir / "authors.parquet"))
        with duckdb_client.connection() as conn:
            return conn.execute(
                f"""
                SELECT num_posts, count(*)
                FROM read_parquet({authors_path})
                GROUP BY num_posts
                ORDER BY num_posts
                """
            ).fetchall()

    def _stream(self, query: str, params: list[object]) -> Iterator[tuple[int, pa.Table]]:
        # DuckDB treats the reader's batch size as a hint and emits a short batch at
        # each internal partition boundary (every 122,880 rows), which would shift every
        # later batch away from read_post_batch's post_seq range. Re-slice the stream
        # so every batch but the last has exactly batch_size rows.
        with duckdb_client.connection() as conn:
            reader = conn.sql(query, params=params).to_arrow_reader(self._batch_size)
            yield from enumerate(self._rebatch(reader, self._batch_size))

    @staticmethod
    def _rebatch(record_batches: Iterable[pa.RecordBatch], size: int) -> Iterator[pa.Table]:
        pending: list[pa.RecordBatch] = []
        pending_rows = 0
        for record_batch in record_batches:
            pending.append(record_batch)
            pending_rows += record_batch.num_rows
            while pending_rows >= size:
                table = pa.Table.from_batches(pending)
                yield table.slice(0, size)
                rest = table.slice(size)
                pending = rest.to_batches()
                pending_rows = rest.num_rows
        if pending_rows:
            yield pa.Table.from_batches(pending)

    def _batch_range(self, batch_index: int) -> tuple[int, int]:
        start = batch_index * self._batch_size
        return start, start + self._batch_size - 1

    def _validate_batch_index(self, batch_index: int) -> None:
        total = self.num_batches()
        if not 0 <= batch_index < total:
            raise IndexError(f"batch_index {batch_index} out of range: {total} batch(es) available")


def _select_list(columns: Sequence[str] | None) -> str:
    # Built only from _POST_COLUMNS, never from the caller's strings, so the names are
    # safe to interpolate into SQL.
    if columns is None:
        return ", ".join(_POST_COLUMNS)
    # A str is itself a Sequence[str], so columns="text" would otherwise be read as the
    # columns "t", "e", "x", "t".
    if isinstance(columns, str):
        raise TypeError(f"columns must be a list of column names, got the string {columns!r}")
    unknown = set(columns) - set(_POST_COLUMNS)
    if unknown:
        raise ValueError(
            f"unknown post column(s) {sorted(unknown)}; expected names from {list(_POST_COLUMNS)}"
        )
    selected = set(columns) | _ALWAYS_SELECTED
    return ", ".join(column for column in _POST_COLUMNS if column in selected)
