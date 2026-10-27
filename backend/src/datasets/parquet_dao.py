import math
from pathlib import Path

import pyarrow as pa

from src.clients import duckdb as duckdb_client
from src.datasets.constants import BatchUnit

DEFAULT_BATCH_SIZE = 1000


def num_batches(dataset_dir: Path, unit: BatchUnit, batch_size: int = DEFAULT_BATCH_SIZE) -> int:
    """Return how many batches of batch_size rows cover authors.parquet or posts.parquet."""
    filename = "authors.parquet" if unit is BatchUnit.AUTHOR else "posts.parquet"
    path = _quote_literal(str(dataset_dir / filename))
    with duckdb_client.connection() as conn:
        row = conn.execute(f"SELECT count(*) FROM read_parquet({path})").fetchone()
    assert row is not None
    total = int(row[0])
    return math.ceil(total / batch_size) if total else 0


def read_author_batch(
    dataset_dir: Path, batch_index: int, batch_size: int = DEFAULT_BATCH_SIZE
) -> pa.Table:
    """Read one batch of authors, with each of their posts as a row.

    An author with no posts appears once, with null post fields. Cutting the batch by
    an author_seq range, rather than offset, guarantees batch_index always returns the
    same rows and that no author is split across two batches.
    """
    start, end = _batch_range(batch_index, batch_size)
    authors_path = _quote_literal(str(dataset_dir / "authors.parquet"))
    posts_path = _quote_literal(str(dataset_dir / "posts.parquet"))
    with duckdb_client.connection() as conn:
        return conn.sql(
            f"""
            SELECT
                a.author_seq, a.author_id, a.username, a.num_posts, a.metadata AS author_metadata,
                p.post_seq, p.post_id, p.text, p.created_at, p.lang, p.metadata AS post_metadata
            FROM read_parquet({authors_path}) a
            LEFT JOIN read_parquet({posts_path}) p ON p.author_seq = a.author_seq
            WHERE a.author_seq BETWEEN ? AND ?
            ORDER BY a.author_seq, p.post_seq
            """,
            params=[start, end],
        ).to_arrow_table()


def read_post_batch(
    dataset_dir: Path, batch_index: int, batch_size: int = DEFAULT_BATCH_SIZE
) -> pa.Table:
    """Read one batch of posts, cut by a post_seq range so results are stable across calls."""
    start, end = _batch_range(batch_index, batch_size)
    posts_path = _quote_literal(str(dataset_dir / "posts.parquet"))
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


def get_author_posts(dataset_dir: Path, author_seq: int) -> pa.Table:
    """Read every post belonging to one author, for retrying a single failed unit of work."""
    posts_path = _quote_literal(str(dataset_dir / "posts.parquet"))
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


def _batch_range(batch_index: int, batch_size: int) -> tuple[int, int]:
    start = batch_index * batch_size
    return start, start + batch_size - 1


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
