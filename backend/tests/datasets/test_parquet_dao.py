from collections.abc import Generator
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from src.datasets.constants import BatchUnit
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


def test_num_batches_covers_every_row(dao: ParquetDAO) -> None:
    assert dao.num_batches(BatchUnit.AUTHOR) == 2
    assert dao.num_batches(BatchUnit.POST) == 2


def test_read_author_batch_is_stable_across_calls(dao: ParquetDAO) -> None:
    first = dao.read_author_batch(0).to_pylist()
    second = dao.read_author_batch(0).to_pylist()

    assert first == second


def test_author_batches_never_split_an_author(dao: ParquetDAO) -> None:
    total = dao.num_batches(BatchUnit.AUTHOR)
    seen: set[int] = set()

    for index in range(total):
        batch = dao.read_author_batch(index).to_pylist()
        batch_author_seqs = {row["author_seq"] for row in batch}
        assert not (batch_author_seqs & seen)
        seen |= batch_author_seqs

    assert seen == {0, 1, 2}


def test_read_author_batch_includes_a_zero_post_author(dao: ParquetDAO) -> None:
    rows = dao.read_author_batch(1).to_pylist()
    zero_post_rows = [row for row in rows if row["num_posts"] == 0]

    assert len(zero_post_rows) == 1
    assert zero_post_rows[0]["post_seq"] is None


def test_read_post_batch_covers_every_kept_post_exactly_once(dao: ParquetDAO) -> None:
    total_batches = dao.num_batches(BatchUnit.POST)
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


def test_read_author_batch_rejects_an_index_past_the_last_batch(dao: ParquetDAO) -> None:
    with pytest.raises(IndexError):
        dao.read_author_batch(dao.num_batches(BatchUnit.AUTHOR))


def test_read_author_batch_rejects_a_negative_index(dao: ParquetDAO) -> None:
    with pytest.raises(IndexError):
        dao.read_author_batch(-1)


def test_read_post_batch_rejects_an_index_past_the_last_batch(dao: ParquetDAO) -> None:
    with pytest.raises(IndexError):
        dao.read_post_batch(dao.num_batches(BatchUnit.POST))


def test_read_post_batch_rejects_a_negative_index(dao: ParquetDAO) -> None:
    with pytest.raises(IndexError):
        dao.read_post_batch(-1)
