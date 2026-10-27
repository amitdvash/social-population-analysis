from pathlib import Path

import pyarrow.parquet as pq
import pytest

from src.datasets.constants import RejectionReason
from src.datasets.exceptions import UnknownColumnError
from src.datasets.ingestion import build_dataset
from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"


def _mapping() -> ColumnMapping:
    return ColumnMapping(
        authors=AuthorColumnMapping(
            author_id="author_id", username="username", metadata_columns=["mbti"]
        ),
        posts=PostColumnMapping(
            post_id="id",
            author_id="author",
            text="body",
            created_at="created_utc",
            lang="lang",
            metadata_columns=["subreddit"],
        ),
    )


def test_build_dataset_reports_reads_and_rejections(tmp_path: Path) -> None:
    report = build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", _mapping(), tmp_path)

    assert (report.authors_read, report.authors_kept) == (3, 3)
    assert (report.posts_read, report.posts_kept) == (7, 3)
    assert report.rejected_posts == {
        RejectionReason.EMPTY_TEXT: 1,
        RejectionReason.DUPLICATE_ID: 1,
        RejectionReason.UNKNOWN_AUTHOR: 1,
        RejectionReason.INVALID_TIMESTAMP: 1,
    }


def test_build_dataset_leaves_only_the_final_parquet_files(tmp_path: Path) -> None:
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", _mapping(), tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["authors.parquet", "posts.parquet"]


def test_build_dataset_computes_num_posts_from_kept_rows_only(tmp_path: Path) -> None:
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", _mapping(), tmp_path)

    authors = pq.read_table(tmp_path / "authors.parquet").to_pylist()
    num_posts_by_author_id = {row["author_id"]: row["num_posts"] for row in authors}

    assert num_posts_by_author_id == {"a1": 2, "a2": 1, "a3": 0}


def test_build_dataset_keeps_each_authors_posts_in_one_contiguous_seq_range(tmp_path: Path) -> None:
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", _mapping(), tmp_path)

    authors = pq.read_table(tmp_path / "authors.parquet").to_pylist()
    posts = pq.read_table(tmp_path / "posts.parquet").to_pylist()

    assert sorted(a["author_seq"] for a in authors) == [0, 1, 2]
    assert sorted(p["post_seq"] for p in posts) == [0, 1, 2]

    seq_by_author_id = {a["author_id"]: a["author_seq"] for a in authors}
    for post in posts:
        assert post["author_seq"] == seq_by_author_id[post["author_id"]]


def test_build_dataset_keeps_extra_mapped_columns_as_metadata(tmp_path: Path) -> None:
    import json

    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", _mapping(), tmp_path)

    authors = pq.read_table(tmp_path / "authors.parquet").to_pylist()
    alice = next(a for a in authors if a["author_id"] == "a1")
    assert json.loads(alice["metadata"]) == {"mbti": "INTJ"}

    posts = pq.read_table(tmp_path / "posts.parquet").to_pylist()
    assert json.loads(posts[0]["metadata"]) == {"subreddit": "test"}


def test_build_dataset_rejects_unknown_mapped_column(tmp_path: Path) -> None:
    mapping = _mapping()
    mapping.posts.text = "does_not_exist"

    with pytest.raises(UnknownColumnError):
        build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", mapping, tmp_path)


def test_build_dataset_dedupes_duplicate_author_id_rows(tmp_path: Path) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,username\na1,alice\na1,alice-dup\na2,bob\n")
    posts_csv.write_text(
        "id,author,body,created_utc\np1,a1,Hello,1000000000\np2,a2,World,1000000100\n"
    )
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )

    report = build_dataset(authors_csv, posts_csv, mapping, tmp_path / "out")

    # A duplicate author_id row must not fan out the author-to-post join: each post
    # still matches exactly one author, so nothing is wrongly flagged as a duplicate.
    assert (report.authors_read, report.authors_kept) == (3, 2)
    assert (report.posts_read, report.posts_kept) == (2, 2)
    assert report.rejected_posts == {}


def test_build_dataset_keeps_the_chronologically_earliest_duplicate(tmp_path: Path) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,username\na1,alice\n")
    # A non-numeric row forces created_utc to be read as text, so if dedup ordered by
    # the raw column instead of the parsed timestamp, string order ("1..." < "9...")
    # would pick the later post instead of the earlier one.
    posts_csv.write_text(
        "id,author,body,created_utc\n"
        "p1,a1,First,999999999\n"
        "p1,a1,Second,1000000001\n"
        "p2,a1,Junk,not-a-number\n"
    )
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    output_dir = tmp_path / "out"

    build_dataset(authors_csv, posts_csv, mapping, output_dir)

    posts = pq.read_table(output_dir / "posts.parquet").to_pylist()
    kept = next(p for p in posts if p["post_id"] == "p1")
    assert kept["text"] == "First"
