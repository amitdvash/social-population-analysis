from collections.abc import Generator
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from src.datasets.ingestion import build_dataset
from src.datasets.parquet_dao import ParquetDAO
from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping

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


def test_iter_posts_for_authors_returns_only_those_authors(dao: ParquetDAO, a1_seq: int) -> None:
    rows = [row for _, batch in dao.iter_posts_for_authors([a1_seq]) for row in batch.to_pylist()]

    assert len(rows) == 2
    assert {row["author_id"] for row in rows} == {"a1"}


def test_iter_posts_for_authors_with_no_authors_yields_nothing(dao: ParquetDAO) -> None:
    assert list(dao.iter_posts_for_authors([])) == []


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
        list(dao.iter_posts_for_authors([a1_seq], columns=columns))[0][1],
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
        list(dao.iter_posts_for_authors([a1_seq], columns=[]))[0][1],
        dao.read_post_batch(0, columns=[]),
        dao.get_author_posts(a1_seq, columns=[]),
    ]

    assert [table.column_names for table in tables] == [["post_seq", "author_seq"]] * 4


def test_every_read_returns_every_column_by_default(dao: ParquetDAO, a1_seq: int) -> None:
    tables = [
        list(dao.iter_post_batches())[0][1],
        list(dao.iter_posts_for_authors([a1_seq]))[0][1],
        dao.read_post_batch(0),
        dao.get_author_posts(a1_seq),
    ]

    assert [table.column_names for table in tables] == [ALL_POST_COLUMNS] * 4


def test_every_read_rejects_an_unknown_column_when_called(dao: ParquetDAO) -> None:
    columns = ["text", "followers"]

    with pytest.raises(ValueError, match="followers"):
        dao.iter_post_batches(columns=columns)
    with pytest.raises(ValueError, match="followers"):
        dao.iter_posts_for_authors([0], columns=columns)
    with pytest.raises(ValueError, match="followers"):
        dao.read_post_batch(0, columns=columns)
    with pytest.raises(ValueError, match="followers"):
        dao.get_author_posts(0, columns=columns)


def test_every_read_rejects_a_single_string_instead_of_a_list(dao: ParquetDAO) -> None:
    with pytest.raises(TypeError, match="'text'"):
        dao.iter_post_batches(columns="text")
    with pytest.raises(TypeError, match="'text'"):
        dao.iter_posts_for_authors([0], columns="text")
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
