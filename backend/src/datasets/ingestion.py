import os
from pathlib import Path

import duckdb

from src.clients import duckdb as duckdb_client
from src.datasets.constants import RejectionReason
from src.datasets.exceptions import UnknownColumnError
from src.datasets.types import (
    AuthorColumnMapping,
    ColumnMapping,
    IngestionReport,
    PostColumnMapping,
)


def build_dataset(
    authors_csv: Path,
    posts_csv: Path,
    mapping: ColumnMapping,
    output_dir: Path,
) -> IngestionReport:
    """Convert an uploaded authors/posts CSV pair into the canonical Parquet tables.

    Writes authors.parquet and posts.parquet under output_dir with dense author_seq
    and post_seq columns, assigned from a fixed sort order so batched reads over them
    are reproducible. The source CSV files are never modified.

    Args:
        authors_csv: Path to the uploaded authors file.
        posts_csv: Path to the uploaded posts file.
        mapping: How the user's columns map to the canonical fields.
        output_dir: Directory the two Parquet files are written into.

    Returns:
        A report of how many rows were read and kept, and why any were rejected.

    Raises:
        UnknownColumnError: A column named in the mapping is not in its CSV file.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    authors_scratch = output_dir / "authors.parquet.building"
    posts_tmp = output_dir / "posts.parquet.tmp"
    authors_tmp = output_dir / "authors.parquet.tmp"

    with duckdb_client.connection() as conn:
        _validate_mapping(
            conn,
            authors_csv,
            [
                mapping.authors.author_id,
                mapping.authors.username,
                *mapping.authors.metadata_columns,
            ],
        )
        _validate_mapping(
            conn,
            posts_csv,
            [
                mapping.posts.post_id,
                mapping.posts.author_id,
                mapping.posts.text,
                mapping.posts.created_at,
                mapping.posts.lang,
                *mapping.posts.metadata_columns,
            ],
        )

        authors_read, authors_kept = _build_authors(
            conn, authors_csv, mapping.authors, authors_scratch
        )
        posts_read, posts_kept, rejected_posts = _build_posts(
            conn, posts_csv, mapping.posts, authors_scratch, posts_tmp
        )
        _finalize_authors(conn, authors_scratch, posts_tmp, authors_tmp)

    # Atomic rename: a crash between COPY and here leaves no half-written output file.
    os.replace(posts_tmp, output_dir / "posts.parquet")
    os.replace(authors_tmp, output_dir / "authors.parquet")
    authors_scratch.unlink()

    return IngestionReport(
        authors_read=authors_read,
        authors_kept=authors_kept,
        posts_read=posts_read,
        posts_kept=posts_kept,
        rejected_posts=rejected_posts,
    )


def _build_authors(
    conn: duckdb.DuckDBPyConnection,
    authors_csv: Path,
    mapping: AuthorColumnMapping,
    scratch_path: Path,
) -> tuple[int, int]:
    """Write every author row to scratch_path with a placeholder num_posts.

    Returns (authors_read, authors_kept). num_posts is filled in later by
    _finalize_authors, once the kept posts are known.
    """
    author_id = _quote_ident(mapping.author_id)
    username_expr = f"{_quote_ident(mapping.username)}::VARCHAR" if mapping.username else "NULL"
    metadata_expr = _metadata_expr(mapping.metadata_columns)
    csv_literal = _quote_literal(str(authors_csv))

    authors_read = _count(conn, f"SELECT count(*) FROM read_csv({csv_literal})")

    conn.execute(
        f"""
        COPY (
            SELECT
                row_number() OVER (ORDER BY author_id) - 1 AS author_seq,
                author_id,
                username,
                0 AS num_posts,
                metadata
            FROM (
                SELECT
                    {author_id}::VARCHAR AS author_id,
                    {username_expr} AS username,
                    {metadata_expr} AS metadata
                FROM read_csv({csv_literal})
                QUALIFY row_number() OVER (PARTITION BY {author_id} ORDER BY {author_id}) = 1
            )
        ) TO {_quote_literal(str(scratch_path))} (FORMAT PARQUET)
        """
    )
    scratch_literal = _quote_literal(str(scratch_path))
    authors_kept = _count(conn, f"SELECT count(*) FROM read_parquet({scratch_literal})")
    return authors_read, authors_kept


def _build_posts(
    conn: duckdb.DuckDBPyConnection,
    posts_csv: Path,
    mapping: PostColumnMapping,
    authors_scratch: Path,
    tmp_path: Path,
) -> tuple[int, int, dict[RejectionReason, int]]:
    """Validate, deduplicate and assign post_seq to post rows, writing kept rows to tmp_path.

    Returns (posts_read, posts_kept, rejected_posts).
    """
    post_id = _quote_ident(mapping.post_id)
    author_id = _quote_ident(mapping.author_id)
    text_col = _quote_ident(mapping.text)
    created_at_col = _quote_ident(mapping.created_at)
    lang_expr = f"{_quote_ident(mapping.lang)}::VARCHAR" if mapping.lang else "NULL"
    metadata_expr = _metadata_expr(mapping.metadata_columns)
    posts_literal = _quote_literal(str(posts_csv))
    authors_literal = _quote_literal(str(authors_scratch))

    conn.execute(
        f"""
        CREATE TEMP TABLE posts_classified AS
        SELECT
            *,
            CASE
                WHEN author_seq IS NULL THEN '{RejectionReason.UNKNOWN_AUTHOR.value}'
                WHEN text IS NULL OR text = '' THEN '{RejectionReason.EMPTY_TEXT.value}'
                WHEN created_at IS NULL THEN '{RejectionReason.INVALID_TIMESTAMP.value}'
                WHEN dedup_rank > 1 THEN '{RejectionReason.DUPLICATE_ID.value}'
            END AS rejection_reason
        FROM (
            SELECT
                *,
                row_number() OVER (
                    PARTITION BY post_id
                    ORDER BY created_at
                ) AS dedup_rank
            FROM (
                SELECT
                    p.{post_id}::VARCHAR AS post_id,
                    p.{author_id}::VARCHAR AS source_author_id,
                    a.author_seq AS author_seq,
                    trim(p.{text_col}::VARCHAR) AS text,
                    COALESCE(
                        TRY_CAST(p.{created_at_col} AS TIMESTAMP),
                        to_timestamp(TRY_CAST(p.{created_at_col}::VARCHAR AS DOUBLE))
                    ) AS created_at,
                    {lang_expr} AS lang,
                    {metadata_expr} AS metadata
                FROM read_csv({posts_literal}) p
                LEFT JOIN read_parquet({authors_literal}) a
                    ON p.{author_id}::VARCHAR = a.author_id
            )
        )
        """
    )

    posts_read = _count(conn, "SELECT count(*) FROM posts_classified")

    conn.execute(
        f"""
        COPY (
            SELECT
                row_number() OVER (ORDER BY author_seq, created_at, post_id) - 1 AS post_seq,
                post_id,
                source_author_id AS author_id,
                author_seq,
                text,
                created_at,
                lang,
                metadata
            FROM posts_classified
            WHERE rejection_reason IS NULL
        ) TO {_quote_literal(str(tmp_path))} (FORMAT PARQUET)
        """
    )
    tmp_literal = _quote_literal(str(tmp_path))
    posts_kept = _count(conn, f"SELECT count(*) FROM read_parquet({tmp_literal})")

    rejected_rows = conn.execute(
        """
        SELECT rejection_reason, count(*)
        FROM posts_classified
        WHERE rejection_reason IS NOT NULL
        GROUP BY rejection_reason
        """
    ).fetchall()
    rejected_posts = {RejectionReason(reason): int(count) for reason, count in rejected_rows}

    conn.execute("DROP TABLE posts_classified")
    return posts_read, posts_kept, rejected_posts


def _finalize_authors(
    conn: duckdb.DuckDBPyConnection,
    authors_scratch: Path,
    posts_tmp: Path,
    authors_tmp: Path,
) -> None:
    """Rewrite the authors table with num_posts computed from the kept posts."""
    conn.execute(
        f"""
        COPY (
            SELECT
                a.author_seq,
                a.author_id,
                a.username,
                COALESCE(p.num_posts, 0) AS num_posts,
                a.metadata
            FROM read_parquet({_quote_literal(str(authors_scratch))}) a
            LEFT JOIN (
                SELECT author_seq, count(*) AS num_posts
                FROM read_parquet({_quote_literal(str(posts_tmp))})
                GROUP BY author_seq
            ) p USING (author_seq)
        ) TO {_quote_literal(str(authors_tmp))} (FORMAT PARQUET)
        """
    )


def _validate_mapping(
    conn: duckdb.DuckDBPyConnection,
    csv_path: Path,
    mapped_columns: list[str | None],
) -> None:
    """Raise UnknownColumnError if any mapped column is absent from csv_path.

    This is also the injection guard: column names are later interpolated into SQL
    identifiers, so only names confirmed to exist in the file's own schema are allowed
    through.
    """
    available = _existing_columns(conn, csv_path)
    for column in mapped_columns:
        if column is not None and column not in available:
            raise UnknownColumnError(
                f"Column {column!r} from the mapping is not in {csv_path.name}"
            )


def _existing_columns(conn: duckdb.DuckDBPyConnection, csv_path: Path) -> set[str]:
    csv_literal = _quote_literal(str(csv_path))
    rows = conn.execute(f"DESCRIBE SELECT * FROM read_csv({csv_literal})").fetchall()
    return {row[0] for row in rows}


def _metadata_expr(columns: list[str]) -> str:
    """Build a JSON object expression from a list of already-validated column names."""
    if not columns:
        return "'{}'"
    pairs = ", ".join(f"{_quote_literal(column)}, {_quote_ident(column)}" for column in columns)
    return f"json_object({pairs})"


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _count(conn: duckdb.DuckDBPyConnection, sql: str) -> int:
    row = conn.execute(sql).fetchone()
    assert row is not None
    return int(row[0])
