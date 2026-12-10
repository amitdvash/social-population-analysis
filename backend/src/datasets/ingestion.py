import os
from pathlib import Path

import duckdb

from src.clients import duckdb as duckdb_client
from src.clients.duckdb import quote_literal
from src.datasets.constants import MAX_POPULATIONS, RejectionReason
from src.datasets.exceptions import TooManyPopulationsError, UnknownColumnError
from src.datasets.types import (
    AuthorColumnMapping,
    ColumnMapping,
    IngestionReport,
    PostColumnMapping,
)

# Parsed in this order: Twitter's native format (which plain TIMESTAMP/TIMESTAMPTZ
# casts never match), then anything with an explicit offset or ISO-like shape, then
# a bare epoch-seconds number. The session time zone is pinned to UTC in
# clients/duckdb.py, so a value with no offset of its own is treated as UTC.
_CREATED_AT_EXPR = """
    COALESCE(
        try_strptime({col}::VARCHAR, '%a %b %d %H:%M:%S %z %Y'),
        TRY_CAST({col}::VARCHAR AS TIMESTAMPTZ),
        to_timestamp(TRY_CAST({col}::VARCHAR AS DOUBLE))
    )
"""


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
        TooManyPopulationsError: The population column has more than MAX_POPULATIONS
            distinct values among the kept authors.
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
                mapping.authors.population,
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

        authors_read, authors_kept, rejected_authors = _build_authors(
            conn, authors_csv, mapping.authors, authors_scratch
        )
        population_counts, authors_without_population = (
            _count_populations(conn, mapping.authors.population, authors_scratch)
            if mapping.authors.population
            else (None, None)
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
        rejected_authors=rejected_authors,
        rejected_posts=rejected_posts,
        population_counts=population_counts,
        authors_without_population=authors_without_population,
    )


def _build_authors(
    conn: duckdb.DuckDBPyConnection,
    authors_csv: Path,
    mapping: AuthorColumnMapping,
    scratch_path: Path,
) -> tuple[int, int, dict[RejectionReason, int]]:
    """Write every valid author row to scratch_path with a placeholder num_posts.

    A row with a missing/blank author_id is rejected. Among rows sharing the same
    author_id, the one appearing first in the file is kept — deterministically,
    not by an arbitrary tie-break.

    Returns (authors_read, authors_kept, rejected_authors). num_posts is filled in
    later by _finalize_authors, once the kept posts are known.
    """
    author_id = _quote_ident(mapping.author_id)
    username_expr = f"{_quote_ident(mapping.username)}::VARCHAR" if mapping.username else "NULL"
    # Typed even when unmapped, so authors.parquet always has a VARCHAR population column.
    population_expr = (
        f"NULLIF(trim({_quote_ident(mapping.population)}::VARCHAR), '')"
        if mapping.population
        else "NULL::VARCHAR"
    )
    metadata_expr = _metadata_expr(mapping.metadata_columns)
    csv_literal = quote_literal(str(authors_csv))

    authors_read = _count(conn, f"SELECT count(*) FROM read_csv({csv_literal}, all_varchar=true)")

    conn.execute(
        f"""
        CREATE TEMP TABLE authors_classified AS
        SELECT
            *,
            CASE
                WHEN author_id IS NULL OR author_id = ''
                    THEN '{RejectionReason.MISSING_AUTHOR_ID.value}'
            END AS rejection_reason
        FROM (
            SELECT
                row_number() OVER () AS source_row,
                {author_id}::VARCHAR AS author_id,
                {username_expr} AS username,
                {population_expr} AS population,
                {metadata_expr} AS metadata
            FROM read_csv({csv_literal}, all_varchar=true)
        )
        """
    )

    rejected_rows = conn.execute(
        """
        SELECT rejection_reason, count(*)
        FROM authors_classified
        WHERE rejection_reason IS NOT NULL
        GROUP BY rejection_reason
        """
    ).fetchall()
    rejected_authors = {RejectionReason(reason): int(count) for reason, count in rejected_rows}

    # author_seq is assigned over the already-deduplicated set (the inner query), not
    # before it: QUALIFY filters after window functions run, so computing author_seq
    # and the QUALIFY-based dedup in the same SELECT would waste a number on every
    # duplicate it drops, leaving gaps instead of a dense 0..N-1 sequence.
    conn.execute(
        f"""
        COPY (
            SELECT
                row_number() OVER (ORDER BY author_id) - 1 AS author_seq,
                author_id,
                username,
                population,
                0 AS num_posts,
                metadata
            FROM (
                SELECT author_id, username, population, metadata
                FROM authors_classified
                WHERE rejection_reason IS NULL
                QUALIFY row_number() OVER (PARTITION BY author_id ORDER BY source_row) = 1
            )
        ) TO {quote_literal(str(scratch_path))} (FORMAT PARQUET)
        """
    )
    scratch_literal = quote_literal(str(scratch_path))
    authors_kept = _count(conn, f"SELECT count(*) FROM read_parquet({scratch_literal})")

    conn.execute("DROP TABLE authors_classified")
    return authors_read, authors_kept, rejected_authors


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
    created_at_expr = _CREATED_AT_EXPR.format(col=f"p.{created_at_col}")
    posts_literal = quote_literal(str(posts_csv))
    authors_literal = quote_literal(str(authors_scratch))

    # Three layers, innermost first:
    #  1. raw per-row canonical fields, joined to the author for its author_seq.
    #  2. other_reason: every rejection check except duplicates. Computed first so
    #     duplicate detection (layer 3) can ignore rows already rejected for another
    #     reason instead of letting them consume a dedup "win" over a genuinely valid
    #     row with the same post_id.
    #  3. dedup_rank, partitioned so that only rows with other_reason IS NULL compete
    #     for a post_id (every already-rejected row gets the same NULL partition key,
    #     so its rank never affects a valid row's rank).
    conn.execute(
        f"""
        CREATE TEMP TABLE posts_classified AS
        SELECT
            *,
            COALESCE(
                other_reason,
                CASE WHEN dedup_rank > 1 THEN '{RejectionReason.DUPLICATE_ID.value}' END
            ) AS rejection_reason
        FROM (
            SELECT
                *,
                row_number() OVER (
                    PARTITION BY CASE WHEN other_reason IS NULL THEN post_id END
                    ORDER BY created_at
                ) AS dedup_rank
            FROM (
                SELECT
                    *,
                    CASE
                        WHEN author_seq IS NULL THEN '{RejectionReason.UNKNOWN_AUTHOR.value}'
                        WHEN post_id IS NULL OR post_id = ''
                            THEN '{RejectionReason.MISSING_POST_ID.value}'
                        WHEN text IS NULL OR text = '' THEN '{RejectionReason.EMPTY_TEXT.value}'
                        WHEN created_at IS NULL THEN '{RejectionReason.INVALID_TIMESTAMP.value}'
                    END AS other_reason
                FROM (
                    SELECT
                        p.{post_id}::VARCHAR AS post_id,
                        p.{author_id}::VARCHAR AS source_author_id,
                        a.author_seq AS author_seq,
                        trim(p.{text_col}::VARCHAR) AS text,
                        {created_at_expr} AS created_at,
                        {lang_expr} AS lang,
                        {metadata_expr} AS metadata
                    FROM read_csv({posts_literal}, all_varchar=true) p
                    LEFT JOIN read_parquet({authors_literal}) a
                        ON p.{author_id}::VARCHAR = a.author_id
                )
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
        ) TO {quote_literal(str(tmp_path))} (FORMAT PARQUET)
        """
    )
    tmp_literal = quote_literal(str(tmp_path))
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


def _count_populations(
    conn: duckdb.DuckDBPyConnection, column: str, authors_scratch: Path
) -> tuple[dict[str, int], int]:
    """Count the kept authors per population value, and those with none.

    Returns (population_counts, authors_without_population).

    Raises:
        TooManyPopulationsError: more than MAX_POPULATIONS distinct values.
    """
    authors = f"read_parquet({quote_literal(str(authors_scratch))})"
    # Counted first, so a column with many values (an id, free text) is refused without
    # fetching a group per value.
    distinct_values = _count(conn, f"SELECT count(DISTINCT population) FROM {authors}")
    if distinct_values > MAX_POPULATIONS:
        raise TooManyPopulationsError(column, distinct_values)
    rows = conn.execute(
        f"SELECT population, count(*) FROM {authors} GROUP BY population"
    ).fetchall()
    counts = {value: int(count) for value, count in rows if value is not None}
    without = next((int(count) for value, count in rows if value is None), 0)
    return counts, without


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
                a.population,
                COALESCE(p.num_posts, 0) AS num_posts,
                a.metadata
            FROM read_parquet({quote_literal(str(authors_scratch))}) a
            LEFT JOIN (
                SELECT author_seq, count(*) AS num_posts
                FROM read_parquet({quote_literal(str(posts_tmp))})
                GROUP BY author_seq
            ) p USING (author_seq)
        ) TO {quote_literal(str(authors_tmp))} (FORMAT PARQUET)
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
    csv_literal = quote_literal(str(csv_path))
    rows = conn.execute(f"DESCRIBE SELECT * FROM read_csv({csv_literal})").fetchall()
    return {row[0] for row in rows}


def _metadata_expr(columns: list[str]) -> str:
    """Build a JSON object expression from a list of already-validated column names."""
    if not columns:
        return "'{}'"
    pairs = ", ".join(f"{quote_literal(column)}, {_quote_ident(column)}" for column in columns)
    return f"json_object({pairs})"


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _count(conn: duckdb.DuckDBPyConnection, sql: str) -> int:
    row = conn.execute(sql).fetchone()
    assert row is not None
    return int(row[0])
