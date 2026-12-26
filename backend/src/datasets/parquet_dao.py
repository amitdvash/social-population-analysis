import math
from collections.abc import Iterable, Iterator, Sequence
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from src.clients import duckdb as duckdb_client
from src.clients.duckdb import quote_literal
from src.shared.post_selection import (
    EVERY_POST,
    LANGUAGE_CODE_MAX_LENGTH,
    PostFilterBase,
    PostSelection,
)
from src.shared.types import PopulationCount, SelectionCount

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
    the pipeline's job. Posts stream in fixed-size batches ordered by post_seq, and a
    PostSelection limits them to some authors and filters. Callers never see DuckDB, SQL, file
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

    def num_batches(self, selection: PostSelection = EVERY_POST) -> int:
        """Return how many batches cover the selected posts."""
        query, params = self._selected_posts(selection, "count(*)")
        with duckdb_client.connection() as conn:
            row = conn.execute(query, params).fetchone()
        assert row is not None
        total = int(row[0])
        return math.ceil(total / self._batch_size) if total else 0

    def iter_post_batches(
        self, selection: PostSelection = EVERY_POST, *, columns: Sequence[str] | None = None
    ) -> Iterator[tuple[int, pa.Table]]:
        """Stream the selected posts in batches of batch_size, ordered by post_seq.

        Returns:
            An iterator of (batch_index, batch) pairs, over one connection and one scan.
        """
        query, params = self._selected_posts(selection, _select_list(columns))
        # return, not yield from: a generator would only check columns on the first next().
        return self._stream(f"{query} ORDER BY post_seq", params)

    def count_selection(self, selection: PostSelection) -> SelectionCount:
        """Return the authors with a selected post and the selected posts, per population.

        The populations come in order, the authors without one last.
        """
        posts, params = self._selected_posts(selection, "author_seq")
        authors_path = quote_literal(str(self.authors_path))
        population = "a.population" if self.has_population_column() else "NULL"
        with duckdb_client.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT {population}::VARCHAR AS population, count(DISTINCT p.author_seq), count(*)
                FROM ({posts}) p
                JOIN read_parquet({authors_path}) a USING (author_seq)
                GROUP BY ALL
                ORDER BY population NULLS LAST
                """,
                params,
            ).fetchall()
        populations = [
            PopulationCount(population=name, authors=authors, posts=posts)
            for name, authors, posts in rows
        ]
        return SelectionCount(
            authors=sum(count.authors for count in populations),
            posts=sum(count.posts for count in populations),
            populations=populations,
        )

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

    def list_author_populations(
        self, post_filters: Sequence[PostFilterBase] = ()
    ) -> list[tuple[int, str | None]]:
        """Return (author_seq, population) of every author with a post the filters keep.

        By author_seq. An author without such a post has nothing to analyze, so a sample
        drawn from this list has as many authors as it asked for. The population is None
        for an author without one, and for every author of a dataset uploaded before
        authors.parquet had a population column.
        """
        authors_path = quote_literal(str(self.authors_path))
        population = "population" if self.has_population_column() else "NULL::VARCHAR"
        with_posts = "num_posts > 0"
        params: list[object] = []
        if post_filters:
            posts, params = self._selected_posts(
                PostSelection(post_filters=post_filters), "author_seq"
            )
            with_posts = f"author_seq IN ({posts})"
        with duckdb_client.connection() as conn:
            return conn.execute(
                f"SELECT author_seq, {population} FROM read_parquet({authors_path}) "
                f"WHERE {with_posts} ORDER BY author_seq",
                params,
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

    def read_post_scope(self) -> tuple[date, date, list[tuple[str, int]]]:
        """Return the UTC days of the first and last post, and (lang, posts) of every language.

        The languages come by posts, most first, each as the languages filter compares it:
        without surrounding whitespace. An empty or blank lang is none, and one longer than the
        filter takes is left out, since a run could not choose it.
        """
        posts_path = quote_literal(str(self.posts_path))
        with duckdb_client.connection() as conn:
            # One scan: the empty grouping set is every post, the other one each language.
            rows = conn.execute(
                f"""
                SELECT GROUPING(lang), lang, min(day), max(day), count(*)
                FROM (
                    SELECT
                        timezone('UTC', created_at)::DATE AS day,
                        CASE WHEN length(trim(lang)) <= ? THEN NULLIF(trim(lang), '') END AS lang
                    FROM read_parquet({posts_path})
                )
                GROUP BY GROUPING SETS ((), (lang))
                """,
                [LANGUAGE_CODE_MAX_LENGTH],
            ).fetchall()
        first_day, last_day = next((first, last) for total, _, first, last, _ in rows if total)
        languages = sorted(
            ((lang, posts) for total, lang, _, _, posts in rows if not total and lang is not None),
            key=lambda language: (-language[1], language[0]),
        )
        return first_day, last_day, languages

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

    def _selected_posts(
        self, selection: PostSelection, select_list: str
    ) -> tuple[str, list[object]]:
        """Return the query of select_list over the selected posts, and its parameters.

        Every filter applies to posts.parquet alone, before any join, so its predicate
        sees only the canonical post columns.
        """
        conditions: list[str] = []
        params: list[object] = []
        if selection.author_seqs is not None:
            conditions.append("author_seq IN (SELECT unnest(?::BIGINT[]))")
            params.append(list(selection.author_seqs))
        for post_filter in selection.post_filters:
            predicate, values = post_filter.predicate()
            conditions.append(f"({predicate})")
            params.extend(values)
        posts_path = quote_literal(str(self.posts_path))
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        return f"SELECT {select_list} FROM read_parquet({posts_path}){where}", params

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
