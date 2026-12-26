from collections.abc import Generator
from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.datasets.ingestion import build_dataset
from src.datasets.parquet_dao import ParquetDAO
from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping
from src.shared.post_selection import PostSelection

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"


@pytest.fixture
def dataset_dir(tmp_path: Path) -> Generator[Path]:
    mapping = ColumnMapping(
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
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", mapping, tmp_path)
    yield tmp_path


@pytest.fixture
def dao(dataset_dir: Path) -> ParquetDAO:
    return ParquetDAO(dataset_dir, batch_size=2)


@pytest.fixture
def a1_seq(dataset_dir: Path) -> int:
    authors = pq.read_table(dataset_dir / "authors.parquet").to_pylist()
    return next(a["author_seq"] for a in authors if a["author_id"] == "a1")


def test_num_batches_covers_every_post(dao: ParquetDAO) -> None:
    assert dao.num_batches() == 2


def test_iter_post_batches_yields_every_post_once_in_order(dao: ParquetDAO) -> None:
    batches = list(dao.iter_post_batches())

    assert [index for index, _ in batches] == [0, 1]
    assert all(batch.num_rows <= 2 for _, batch in batches)
    post_seqs = [row["post_seq"] for _, batch in batches for row in batch.to_pylist()]
    assert post_seqs == [0, 1, 2]


def test_iter_post_batches_of_some_authors_returns_only_those_authors(
    dao: ParquetDAO, a1_seq: int
) -> None:
    rows = [
        row
        for _, batch in dao.iter_post_batches(PostSelection(author_seqs=[a1_seq]))
        for row in batch.to_pylist()
    ]

    assert len(rows) == 2
    assert {row["author_id"] for row in rows} == {"a1"}


def test_iter_post_batches_of_some_authors_with_no_authors_yields_nothing(dao: ParquetDAO) -> None:
    assert list(dao.iter_post_batches(PostSelection(author_seqs=[]))) == []


def test_read_post_batch_covers_every_kept_post_exactly_once(dao: ParquetDAO) -> None:
    total_batches = dao.num_batches()
    seq_seen: list[int] = []

    for index in range(total_batches):
        batch = dao.read_post_batch(index).to_pylist()
        seq_seen.extend(row["post_seq"] for row in batch)

    assert sorted(seq_seen) == [0, 1, 2]


def test_get_author_posts_returns_only_that_authors_posts(dao: ParquetDAO, a1_seq: int) -> None:
    posts = dao.get_author_posts(a1_seq).to_pylist()

    assert len(posts) == 2
    assert {p["author_id"] for p in posts} == {"a1"}


ALL_POST_COLUMNS = [
    "post_seq",
    "post_id",
    "author_id",
    "author_seq",
    "text",
    "created_at",
    "lang",
    "metadata",
]


def test_every_read_returns_the_selected_columns_plus_seq_columns_in_canonical_order(
    dao: ParquetDAO, a1_seq: int
) -> None:
    columns = ["text", "post_id"]

    tables = [
        list(dao.iter_post_batches(columns=columns))[0][1],
        list(dao.iter_post_batches(PostSelection(author_seqs=[a1_seq]), columns=columns))[0][1],
        dao.read_post_batch(0, columns=columns),
        dao.get_author_posts(a1_seq, columns=columns),
    ]

    expected = ["post_seq", "post_id", "author_seq", "text"]
    assert [table.column_names for table in tables] == [expected] * 4


def test_every_read_with_an_empty_column_list_returns_only_the_seq_columns(
    dao: ParquetDAO, a1_seq: int
) -> None:
    tables = [
        list(dao.iter_post_batches(columns=[]))[0][1],
        list(dao.iter_post_batches(PostSelection(author_seqs=[a1_seq]), columns=[]))[0][1],
        dao.read_post_batch(0, columns=[]),
        dao.get_author_posts(a1_seq, columns=[]),
    ]

    assert [table.column_names for table in tables] == [["post_seq", "author_seq"]] * 4


def test_every_read_returns_every_column_by_default(dao: ParquetDAO, a1_seq: int) -> None:
    tables = [
        list(dao.iter_post_batches())[0][1],
        list(dao.iter_post_batches(PostSelection(author_seqs=[a1_seq])))[0][1],
        dao.read_post_batch(0),
        dao.get_author_posts(a1_seq),
    ]

    assert [table.column_names for table in tables] == [ALL_POST_COLUMNS] * 4


def test_every_read_rejects_an_unknown_column_when_called(dao: ParquetDAO) -> None:
    columns = ["text", "followers"]

    with pytest.raises(ValueError, match="followers"):
        dao.iter_post_batches(columns=columns)
    with pytest.raises(ValueError, match="followers"):
        dao.iter_post_batches(PostSelection(author_seqs=[0]), columns=columns)
    with pytest.raises(ValueError, match="followers"):
        dao.read_post_batch(0, columns=columns)
    with pytest.raises(ValueError, match="followers"):
        dao.get_author_posts(0, columns=columns)


def test_every_read_rejects_a_single_string_instead_of_a_list(dao: ParquetDAO) -> None:
    with pytest.raises(TypeError, match="'text'"):
        dao.iter_post_batches(columns="text")
    with pytest.raises(TypeError, match="'text'"):
        dao.iter_post_batches(PostSelection(author_seqs=[0]), columns="text")
    with pytest.raises(TypeError, match="'text'"):
        dao.read_post_batch(0, columns="text")
    with pytest.raises(TypeError, match="'text'"):
        dao.get_author_posts(0, columns="text")


def test_selecting_columns_keeps_the_same_rows_in_each_batch(dao: ParquetDAO) -> None:
    columns = ["post_id", "author_id", "text"]

    selected_batches = list(dao.iter_post_batches(columns=columns))
    full_batches = list(dao.iter_post_batches())

    assert [index for index, _ in selected_batches] == [index for index, _ in full_batches]
    for (index, selected), (_, full) in zip(selected_batches, full_batches, strict=True):
        assert selected["post_seq"].equals(full["post_seq"])
        assert selected.equals(dao.read_post_batch(index, columns=columns))


def test_parquet_dao_rejects_zero_or_negative_batch_size(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        ParquetDAO(tmp_path, batch_size=0)

    with pytest.raises(ValueError):
        ParquetDAO(tmp_path, batch_size=-1)


def test_read_post_batch_rejects_an_index_past_the_last_batch(dao: ParquetDAO) -> None:
    with pytest.raises(IndexError):
        dao.read_post_batch(dao.num_batches())


def test_read_post_batch_rejects_a_negative_index(dao: ParquetDAO) -> None:
    with pytest.raises(IndexError):
        dao.read_post_batch(-1)


# DuckDB's internal partition size (duckdb 2.0.0), where streamed batches used to
# drift away from read_post_batch's post_seq ranges. The large dataset must cross it.
DUCKDB_PARTITION_ROWS = 122_880
LARGE_NUM_POSTS = 130_000
POSTS_PER_AUTHOR = 50


@pytest.fixture(scope="module")
def large_dataset_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    dataset_dir = tmp_path_factory.mktemp("large_dataset")
    seqs = range(LARGE_NUM_POSTS)
    posts = pa.table(
        {
            "post_seq": pa.array(seqs, pa.int64()),
            "post_id": [f"p{seq}" for seq in seqs],
            "author_id": [f"a{seq // POSTS_PER_AUTHOR}" for seq in seqs],
            "author_seq": pa.array([seq // POSTS_PER_AUTHOR for seq in seqs], pa.int64()),
            "text": ["synthetic post"] * LARGE_NUM_POSTS,
            "created_at": pa.array(seqs, pa.timestamp("s", tz="UTC")),
            "lang": ["en"] * LARGE_NUM_POSTS,
            "metadata": ["{}"] * LARGE_NUM_POSTS,
        }
    )
    pq.write_table(posts, dataset_dir / "posts.parquet")
    return dataset_dir


@pytest.mark.parametrize("batch_size", [1000, 3000, 7])
def test_iter_post_batches_yields_exact_post_seq_ranges(
    large_dataset_dir: Path, batch_size: int
) -> None:
    dao = ParquetDAO(large_dataset_dir, batch_size=batch_size)

    batches = list(dao.iter_post_batches())

    assert [index for index, _ in batches] == list(range(dao.num_batches()))
    for index, batch in batches:
        start = index * batch_size
        expected = list(range(start, min(start + batch_size, LARGE_NUM_POSTS)))
        assert batch["post_seq"].to_pylist() == expected


@pytest.mark.parametrize("batch_size", [1000, 3000])
def test_iter_post_batches_matches_read_post_batch_at_every_index(
    large_dataset_dir: Path, batch_size: int
) -> None:
    dao = ParquetDAO(large_dataset_dir, batch_size=batch_size)

    for index, batch in dao.iter_post_batches():
        assert batch.equals(dao.read_post_batch(index))


def test_iter_post_batches_matches_read_post_batch_across_a_duckdb_partition_boundary(
    large_dataset_dir: Path,
) -> None:
    # Comparing all ~18,600 batches of 7 would take minutes (one query each); these
    # cover the batch that straddles the partition boundary, its neighbors and the last one.
    batch_size = 7
    dao = ParquetDAO(large_dataset_dir, batch_size=batch_size)
    straddling = DUCKDB_PARTITION_ROWS // batch_size
    checked = {straddling - 1, straddling, straddling + 1, dao.num_batches() - 1}

    for index, batch in dao.iter_post_batches():
        if index in checked:
            assert batch.equals(dao.read_post_batch(index))


def test_iter_post_batches_of_some_authors_yields_full_batches_except_the_last(
    large_dataset_dir: Path,
) -> None:
    dao = ParquetDAO(large_dataset_dir, batch_size=1000)
    all_authors = range(LARGE_NUM_POSTS // POSTS_PER_AUTHOR)

    sizes = [
        batch.num_rows for _, batch in dao.iter_post_batches(PostSelection(author_seqs=all_authors))
    ]

    assert sum(sizes) == LARGE_NUM_POSTS
    assert all(size == 1000 for size in sizes[:-1])


def _record_batches(*sizes: int) -> list[pa.RecordBatch]:
    batches, start = [], 0
    for size in sizes:
        batches.append(pa.record_batch({"post_seq": list(range(start, start + size))}))
        start += size
    return batches


def test_rebatch_cuts_uneven_pieces_into_equal_batches() -> None:
    tables = list(ParquetDAO._rebatch(_record_batches(5, 3, 12), size=7))

    assert [table.num_rows for table in tables] == [7, 7, 6]
    assert [seq for table in tables for seq in table["post_seq"].to_pylist()] == list(range(20))


def test_rebatch_of_no_pieces_yields_nothing() -> None:
    assert list(ParquetDAO._rebatch([], size=7)) == []


def _write_authors(dataset_dir: Path, columns: dict[str, list[str | None]]) -> ParquetDAO:
    pq.write_table(pa.table(columns), dataset_dir / "authors.parquet")
    return ParquetDAO(dataset_dir)


def test_read_populations_returns_the_authors_that_have_one(tmp_path: Path) -> None:
    dao = _write_authors(
        tmp_path, {"author_id": ["a1", "a2", "a3"], "population": ["left", None, "right"]}
    )

    assert dao.read_populations() == {"a1": "left", "a3": "right"}


def test_read_populations_is_empty_for_a_dataset_without_the_column(tmp_path: Path) -> None:
    dao = _write_authors(tmp_path, {"author_id": ["a1"], "username": ["alice"]})

    assert dao.read_populations() == {}


def test_read_populations_is_empty_when_no_population_was_mapped(dao: ParquetDAO) -> None:
    assert dao.read_populations() == {}


def test_posts_are_counted_per_month_without_a_population_when_none_was_mapped(
    dao: ParquetDAO,
) -> None:
    # The three kept sample posts were all written in September 2001.
    assert dao.count_posts_by_month_and_population() == [(date(2001, 9, 1), None, 3)]


def test_posts_are_counted_per_month_and_population(tmp_path: Path) -> None:
    mapping = ColumnMapping(
        authors=AuthorColumnMapping(author_id="author_id", population="country"),
        posts=PostColumnMapping(
            post_id="id", author_id="author", text="body", created_at="created_utc"
        ),
    )
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", mapping, tmp_path)

    # a1 (IL) kept two posts and a2 (US) one.
    assert ParquetDAO(tmp_path).count_posts_by_month_and_population() == [
        (date(2001, 9, 1), "IL", 2),
        (date(2001, 9, 1), "US", 1),
    ]


def test_posts_of_a_dataset_from_before_populations_have_none(tmp_path: Path) -> None:
    pq.write_table(pa.table({"author_seq": [0], "author_id": ["a1"]}), tmp_path / "authors.parquet")
    pq.write_table(
        pa.table(
            {
                "author_seq": [0, 0],
                "created_at": [
                    datetime(2020, 1, 31, 23, 0, tzinfo=UTC),
                    datetime(2020, 2, 1, 1, 0, tzinfo=UTC),
                ],
            }
        ),
        tmp_path / "posts.parquet",
    )

    assert ParquetDAO(tmp_path).count_posts_by_month_and_population() == [
        (date(2020, 1, 1), None, 1),
        (date(2020, 2, 1), None, 1),
    ]


def test_authors_are_counted_by_how_many_posts_they_kept(dao: ParquetDAO) -> None:
    # a3 kept no post, a2 one and a1 two.
    assert dao.count_authors_by_num_posts() == [(0, 1), (1, 1), (2, 1)]
