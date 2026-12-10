from pathlib import Path

import pyarrow.parquet as pq
import pytest

from src.datasets.constants import RejectionReason
from src.datasets.exceptions import TooManyPopulationsError, UnknownColumnError
from src.datasets.ingestion import build_dataset
from src.datasets.types import (
    AuthorColumnMapping,
    ColumnMapping,
    IngestionReport,
    PostColumnMapping,
)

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


def test_build_dataset_rejects_posts_with_a_missing_post_id(tmp_path: Path) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,username\na1,alice\n")
    posts_csv.write_text(
        "id,author,body,created_utc\n,a1,Blank id,1000000000\np1,a1,Valid,1000000100\n"
    )
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )

    report = build_dataset(authors_csv, posts_csv, mapping, tmp_path / "out")

    assert report.rejected_posts == {RejectionReason.MISSING_POST_ID: 1}
    assert report.posts_kept == 1


def test_build_dataset_does_not_lose_a_valid_post_to_a_rejected_duplicate(
    tmp_path: Path,
) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,username\na1,alice\n")
    # p1's first copy is empty text (rejected on its own terms). Its decoy must not
    # also consume the one dedup "slot" for post_id p1 and sink the real copy.
    posts_csv.write_text(
        "id,author,body,created_utc\np1,a1,,1000000000\np1,a1,Real text,1000000100\n"
    )
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    output_dir = tmp_path / "out"

    report = build_dataset(authors_csv, posts_csv, mapping, output_dir)

    assert report.rejected_posts == {RejectionReason.EMPTY_TEXT: 1}
    posts = pq.read_table(output_dir / "posts.parquet").to_pylist()
    assert [p["text"] for p in posts] == ["Real text"]


def test_build_dataset_parses_twitters_native_timestamp_format(tmp_path: Path) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,username\na1,alice\n")
    posts_csv.write_text("id,author,body,created_utc\np1,a1,Tweet,Wed Oct 10 20:19:24 +0000 2018\n")
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    output_dir = tmp_path / "out"

    report = build_dataset(authors_csv, posts_csv, mapping, output_dir)

    assert report.rejected_posts == {}
    posts = pq.read_table(output_dir / "posts.parquet").to_pylist()
    assert posts[0]["created_at"].isoformat() == "2018-10-10T20:19:24+00:00"


def test_build_dataset_preserves_an_explicit_utc_offset(tmp_path: Path) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,username\na1,alice\n")
    # 10:00 at +05:00 is 05:00 UTC. Dropping the offset would wrongly store 10:00 UTC.
    posts_csv.write_text("id,author,body,created_utc\np1,a1,Post,2020-01-01T10:00:00+05:00\n")
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    output_dir = tmp_path / "out"

    build_dataset(authors_csv, posts_csv, mapping, output_dir)

    posts = pq.read_table(output_dir / "posts.parquet").to_pylist()
    assert posts[0]["created_at"].isoformat() == "2020-01-01T05:00:00+00:00"


def test_build_dataset_author_dedup_keeps_the_first_row_in_file_order(
    tmp_path: Path,
) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    # Ordering the dedup tie-break by anything other than file order (e.g. by the
    # duplicated key itself, which is a no-op) makes the winner arbitrary.
    authors_csv.write_text("author_id,username\na1,first-row\na1,second-row\n")
    posts_csv.write_text("id,author,body,created_utc\np1,a1,Hi,1000000000\n")
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    output_dir = tmp_path / "out"

    build_dataset(authors_csv, posts_csv, mapping, output_dir)

    authors = pq.read_table(output_dir / "authors.parquet").to_pylist()
    assert [a["username"] for a in authors] == ["first-row"]
    assert [a["author_seq"] for a in authors] == [0]


def test_build_dataset_rejects_authors_with_a_missing_author_id(tmp_path: Path) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,username\n,blank\na1,alice\n")
    posts_csv.write_text("id,author,body,created_utc\np1,a1,Hi,1000000000\n")
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )

    report = build_dataset(authors_csv, posts_csv, mapping, tmp_path / "out")

    assert report.rejected_authors == {RejectionReason.MISSING_AUTHOR_ID: 1}
    assert report.authors_kept == 1


def test_build_dataset_join_is_not_broken_by_type_sniffing(tmp_path: Path) -> None:
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    # A leading zero makes an otherwise-numeric-looking id a case where the two
    # files' independent type sniffing could disagree (e.g. BIGINT vs VARCHAR),
    # silently turning "007" into "7" on one side and breaking the join.
    authors_csv.write_text("author_id,username\n007,alice\n")
    posts_csv.write_text("id,author,body,created_utc\np1,007,Hi,1000000000\n")
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", username="username"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    output_dir = tmp_path / "out"

    report = build_dataset(authors_csv, posts_csv, mapping, output_dir)

    assert report.rejected_posts == {}
    authors = pq.read_table(output_dir / "authors.parquet").to_pylist()
    assert authors[0]["author_id"] == "007"


def _build_with_population(
    tmp_path: Path, authors_rows: str, population: str | None = "role"
) -> tuple[IngestionReport, list[dict[str, object]]]:
    """Ingest authors with a role column and one post; return the report and the authors."""
    authors_csv = tmp_path / "authors.csv"
    posts_csv = tmp_path / "posts.csv"
    authors_csv.write_text("author_id,role\n" + authors_rows)
    posts_csv.write_text("id,author,body,created_utc\np1,a1,Hello,1000000000\n")
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", population=population),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    output_dir = tmp_path / "out"
    report = build_dataset(authors_csv, posts_csv, mapping, output_dir)
    return report, pq.read_table(output_dir / "authors.parquet").to_pylist()


def test_build_dataset_keeps_the_population_and_counts_kept_authors(tmp_path: Path) -> None:
    # a1's duplicate row and the id-less row are rejected, so their values ("nurse",
    # "chef") count toward neither the counts nor the four-value limit.
    report, authors = _build_with_population(
        tmp_path, "a1, doctor \na1,nurse\na2,doctor\na3,\na4,  \n,chef\n"
    )

    assert {a["author_id"]: a["population"] for a in authors} == {
        "a1": "doctor",
        "a2": "doctor",
        "a3": None,
        "a4": None,
    }
    assert report.population_counts == {"doctor": 2}
    assert report.authors_without_population == 2


def test_build_dataset_treats_population_values_as_case_sensitive(tmp_path: Path) -> None:
    report, _ = _build_with_population(tmp_path, "a1,Nurse\na2,nurse\n")

    assert report.population_counts == {"Nurse": 1, "nurse": 1}
    assert report.authors_without_population == 0


def test_build_dataset_refuses_more_than_four_populations(tmp_path: Path) -> None:
    with pytest.raises(TooManyPopulationsError) as raised:
        _build_with_population(tmp_path, "a1,v1\na2,v2\na3,v3\na4,v4\na5,v5\na6,\n")

    assert raised.value.message == (
        "The population column 'role' has 5 distinct values; at most 4 are allowed. "
        "Choose another column, or no population column."
    )


def test_build_dataset_without_a_population_column_stores_a_null_string_column(
    tmp_path: Path,
) -> None:
    report, authors = _build_with_population(tmp_path, "a1,doctor\n", population=None)

    assert report.population_counts is None
    assert report.authors_without_population is None
    assert [a["population"] for a in authors] == [None]
    schema = pq.read_schema(tmp_path / "out" / "authors.parquet")
    assert schema.field("population").type == "string"
