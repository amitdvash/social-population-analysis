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


def test_num_batches_covers_every_post(dao: ParquetDAO) -> None:
    assert dao.num_batches() == 2


def test_iter_post_batches_yields_every_post_once_in_order(dao: ParquetDAO) -> None:
    batches = list(dao.iter_post_batches())

    assert [index for index, _ in batches] == [0, 1]
    assert all(batch.num_rows <= 2 for _, batch in batches)
    post_seqs = [row["post_seq"] for _, batch in batches for row in batch.to_pylist()]
    assert post_seqs == [0, 1, 2]


def test_iter_posts_for_authors_returns_only_those_authors(
    dataset_dir: Path, dao: ParquetDAO
) -> None:
    authors = pq.read_table(dataset_dir / "authors.parquet").to_pylist()
    a1_seq = next(a["author_seq"] for a in authors if a["author_id"] == "a1")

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


def test_get_author_posts_returns_only_that_authors_posts(
    dataset_dir: Path, dao: ParquetDAO
) -> None:
    authors = pq.read_table(dataset_dir / "authors.parquet").to_pylist()
    a1_seq = next(a["author_seq"] for a in authors if a["author_id"] == "a1")

    posts = dao.get_author_posts(a1_seq).to_pylist()

    assert len(posts) == 2
    assert {p["author_id"] for p in posts} == {"a1"}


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
