from collections.abc import Generator
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from src.datasets.constants import BatchUnit
from src.datasets.ingestion import build_dataset
from src.datasets.parquet_dao import (
    get_author_posts,
    num_batches,
    read_author_batch,
    read_post_batch,
)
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


def test_num_batches_covers_every_row(dataset_dir: Path) -> None:
    assert num_batches(dataset_dir, BatchUnit.AUTHOR, batch_size=2) == 2
    assert num_batches(dataset_dir, BatchUnit.POST, batch_size=2) == 2


def test_read_author_batch_is_stable_across_calls(dataset_dir: Path) -> None:
    first = read_author_batch(dataset_dir, 0, batch_size=2).to_pylist()
    second = read_author_batch(dataset_dir, 0, batch_size=2).to_pylist()

    assert first == second


def test_author_batches_never_split_an_author(dataset_dir: Path) -> None:
    total = num_batches(dataset_dir, BatchUnit.AUTHOR, batch_size=2)
    seen: set[int] = set()

    for index in range(total):
        batch = read_author_batch(dataset_dir, index, batch_size=2).to_pylist()
        batch_author_seqs = {row["author_seq"] for row in batch}
        assert not (batch_author_seqs & seen)
        seen |= batch_author_seqs

    assert seen == {0, 1, 2}


def test_read_author_batch_includes_a_zero_post_author(dataset_dir: Path) -> None:
    rows = read_author_batch(dataset_dir, 1, batch_size=2).to_pylist()
    zero_post_rows = [row for row in rows if row["num_posts"] == 0]

    assert len(zero_post_rows) == 1
    assert zero_post_rows[0]["post_seq"] is None


def test_read_post_batch_covers_every_kept_post_exactly_once(dataset_dir: Path) -> None:
    total_batches = num_batches(dataset_dir, BatchUnit.POST, batch_size=2)
    seq_seen: list[int] = []

    for index in range(total_batches):
        batch = read_post_batch(dataset_dir, index, batch_size=2).to_pylist()
        seq_seen.extend(row["post_seq"] for row in batch)

    assert sorted(seq_seen) == [0, 1, 2]


def test_get_author_posts_returns_only_that_authors_posts(dataset_dir: Path) -> None:
    authors = pq.read_table(dataset_dir / "authors.parquet").to_pylist()
    a1_seq = next(a["author_seq"] for a in authors if a["author_id"] == "a1")

    posts = get_author_posts(dataset_dir, a1_seq).to_pylist()

    assert len(posts) == 2
    assert {p["author_id"] for p in posts} == {"a1"}
