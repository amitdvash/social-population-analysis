import math
from pathlib import Path

import pyarrow as pa

from src.clients import duckdb as duckdb_client
from src.clients.duckdb import quote_literal
from src.datasets.constants import BatchUnit

DEFAULT_BATCH_SIZE = 1000


class ParquetDAO:
    """Read-only access to one ingested dataset's authors.parquet and posts.parquet.

    Every read is a range filter on author_seq or post_seq, so a given batch_index
    always returns the same rows for the lifetime of this reader, and no author's
    posts ever cross a batch boundary. Callers never see DuckDB, SQL, file paths or
    quoting — only dataset_dir and batch_size at construction, and a batch index or
    author_seq per call.
    """

    def __init__(self, dataset_dir: Path, batch_size: int = DEFAULT_BATCH_SIZE) -> None:
        if batch_size <= 0:
            raise ValueError(f"batch_size must be positive, got {batch_size}")
        self._dataset_dir = dataset_dir
        self._batch_size = batch_size

    def num_batches(self, unit: BatchUnit) -> int:
        """Return how many batches cover authors.parquet or posts.parquet."""
        filename = "authors.parquet" if unit is BatchUnit.AUTHOR else "posts.parquet"
        path = quote_literal(str(self._dataset_dir / filename))
        with duckdb_client.connection() as conn:
            row = conn.execute(f"SELECT count(*) FROM read_parquet({path})").fetchone()
        assert row is not None
        total = int(row[0])
        return math.ceil(total / self._batch_size) if total else 0

    def read_author_batch(self, batch_index: int) -> pa.Table:
        """Read one batch of authors, with each of their posts as a row.

        An author with no posts appears once, with null post fields.
        """
        self._validate_batch_index(batch_index, BatchUnit.AUTHOR)
        start, end = self._batch_range(batch_index)
        authors_path = quote_literal(str(self._dataset_dir / "authors.parquet"))
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        with duckdb_client.connection() as conn:
            return conn.sql(
                f"""
                SELECT
                    a.author_seq, a.author_id, a.username, a.num_posts,
                    a.metadata AS author_metadata,
                    p.post_seq, p.post_id, p.text, p.created_at, p.lang,
                    p.metadata AS post_metadata
                FROM read_parquet({authors_path}) a
                LEFT JOIN read_parquet({posts_path}) p ON p.author_seq = a.author_seq
                WHERE a.author_seq BETWEEN ? AND ?
                ORDER BY a.author_seq, p.post_seq
                """,
                params=[start, end],
            ).to_arrow_table()

    def read_post_batch(self, batch_index: int) -> pa.Table:
        """Read one batch of posts."""
        self._validate_batch_index(batch_index, BatchUnit.POST)
        start, end = self._batch_range(batch_index)
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        with duckdb_client.connection() as conn:
            return conn.sql(
                f"""
                SELECT post_seq, post_id, author_id, author_seq, text, created_at, lang, metadata
                FROM read_parquet({posts_path})
                WHERE post_seq BETWEEN ? AND ?
                ORDER BY post_seq
                """,
                params=[start, end],
            ).to_arrow_table()

    def get_author_posts(self, author_seq: int) -> pa.Table:
        """Read every post belonging to one author, for retrying a single failed unit of work."""
        posts_path = quote_literal(str(self._dataset_dir / "posts.parquet"))
        with duckdb_client.connection() as conn:
            return conn.sql(
                f"""
                SELECT post_seq, post_id, author_id, author_seq, text, created_at, lang, metadata
                FROM read_parquet({posts_path})
                WHERE author_seq = ?
                ORDER BY post_seq
                """,
                params=[author_seq],
            ).to_arrow_table()

    def _batch_range(self, batch_index: int) -> tuple[int, int]:
        start = batch_index * self._batch_size
        return start, start + self._batch_size - 1

    def _validate_batch_index(self, batch_index: int, unit: BatchUnit) -> None:
        total = self.num_batches(unit)
        if not 0 <= batch_index < total:
            raise IndexError(f"batch_index {batch_index} out of range: {total} batch(es) available")
