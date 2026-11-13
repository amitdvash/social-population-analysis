from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import override

import pyarrow as pa
import pytest

from src.datasets.ingestion import build_dataset
from src.datasets.mapping_loader import load_mapping
from src.datasets.parquet_dao import ParquetDAO
from src.shared.batch_source import AuthorBatchSource, ParquetBatchSource
from src.shared.pipeline import run_pipeline
from src.shared.types import Batch, BatchResult, RunSummary
from tests.shared.test_pipeline import InMemoryResultStore


class FakeParquetDAO(ParquetDAO):
    """Yields preset (index, table) pairs, counting them, then optionally raises."""

    def __init__(
        self, pairs: list[tuple[int, pa.Table]], error_after: Exception | None = None
    ) -> None:
        # Subclassing lets mypy check the fake against ParquetDAO; the constructor does no I/O.
        super().__init__(Path("unused"))
        self._pairs = pairs
        self._error_after = error_after
        self.produced = 0

    @override
    def iter_post_batches(self) -> Iterator[tuple[int, pa.Table]]:
        for pair in self._pairs:
            self.produced += 1
            yield pair
        if self._error_after is not None:
            raise self._error_after


def _source(dao: FakeParquetDAO) -> ParquetBatchSource:
    return ParquetBatchSource(dao)


def _table(*post_seqs: int) -> pa.Table:
    return pa.table({"post_seq": list(post_seqs)})


def test_iter_batches_preserves_order_indexes_and_tables() -> None:
    table_a, table_b = _table(0, 1), _table(2)
    dao = FakeParquetDAO([(5, table_a), (6, table_b)])

    batches = list(_source(dao).iter_batches())

    assert [batch.index for batch in batches] == [5, 6]
    assert batches[0].table is table_a
    assert batches[1].table is table_b


def test_iter_batches_is_lazy() -> None:
    dao = FakeParquetDAO([(0, _table(0)), (1, _table(1))])

    batches = _source(dao).iter_batches()
    assert dao.produced == 0

    next(batches)
    assert dao.produced == 1


def test_iter_batches_on_empty_stream_yields_nothing() -> None:
    assert list(_source(FakeParquetDAO([])).iter_batches()) == []


def test_iter_batches_propagates_dao_errors() -> None:
    dao = FakeParquetDAO([(0, _table(0))], error_after=OSError("boom"))
    batches = _source(dao).iter_batches()

    assert next(batches).index == 0
    with pytest.raises(OSError, match="boom"):
        next(batches)


def _posts_dao(
    *chunks: Sequence[int | None], error_after: Exception | None = None
) -> FakeParquetDAO:
    """Fake DAO streaming the given author_seq chunks, with post_seq numbered across chunks."""
    pairs: list[tuple[int, pa.Table]] = []
    post_seq = 0
    for chunk_index, author_seqs in enumerate(chunks):
        post_seqs = list(range(post_seq, post_seq + len(author_seqs)))
        post_seq += len(author_seqs)
        table = pa.table(
            {
                "post_seq": pa.array(post_seqs, pa.int64()),
                "author_seq": pa.array(author_seqs, pa.int64()),
            }
        )
        pairs.append((chunk_index, table))
    return FakeParquetDAO(pairs, error_after=error_after)


def _author_batches(dao: FakeParquetDAO, authors_per_batch: int) -> list[tuple[int, list[int]]]:
    """Run an AuthorBatchSource and return each batch's index and author_seq column."""
    return [
        (batch.index, batch.table["author_seq"].to_pylist())
        for batch in AuthorBatchSource(dao, authors_per_batch).iter_batches()
    ]


def test_author_batches_group_authors_by_seq_range() -> None:
    dao = _posts_dao([0, 0, 1, 2, 3])

    assert _author_batches(dao, 2) == [(0, [0, 0, 1]), (1, [2, 3])]


def test_author_spanning_chunks_stays_in_one_batch() -> None:
    dao = _posts_dao([0, 1], [1, 1], [1, 2])

    assert _author_batches(dao, 1) == [(0, [0]), (1, [1, 1, 1, 1]), (2, [2])]


_TEN_POSTS = [0, 0, 1, 2, 2, 2, 3, 5, 5, 6]


@pytest.mark.parametrize(
    "chunk_sizes",
    [[10], [1] * 10, [3, 1, 6]],
    ids=["one-chunk", "one-row-chunks", "uneven-chunks"],
)
def test_author_batches_do_not_depend_on_chunking(chunk_sizes: list[int]) -> None:
    chunks: list[list[int]] = []
    offset = 0
    for size in chunk_sizes:
        chunks.append(_TEN_POSTS[offset : offset + size])
        offset += size

    batches = [
        (batch.index, batch.table["post_seq"].to_pylist())
        for batch in AuthorBatchSource(_posts_dao(*chunks), 2).iter_batches()
    ]

    assert batches == [(0, [0, 1, 2]), (1, [3, 4, 5, 6]), (2, [7, 8]), (3, [9])]


def test_authors_without_posts_leave_gaps_not_empty_batches() -> None:
    dao = _posts_dao([0, 1, 6])

    assert _author_batches(dao, 2) == [(0, [0, 1]), (3, [6])]


def test_author_batches_keep_columns_and_row_order() -> None:
    dao = _posts_dao([0, 0], [0, 1])

    batches = list(AuthorBatchSource(dao, 2).iter_batches())

    assert len(batches) == 1
    assert batches[0].table.schema == pa.schema(
        [("post_seq", pa.int64()), ("author_seq", pa.int64())]
    )
    assert batches[0].table["post_seq"].to_pylist() == [0, 1, 2, 3]


def test_author_batches_are_lazy() -> None:
    dao = _posts_dao([0], [1], [2])

    batches = AuthorBatchSource(dao, 1).iter_batches()
    assert dao.produced == 0

    assert next(batches).index == 0
    # Group 0 can only be closed once the first row of group 1 has been read.
    assert dao.produced == 2


def test_author_batches_on_empty_stream_yield_nothing() -> None:
    assert _author_batches(_posts_dao(), 1) == []
    assert _author_batches(_posts_dao([0], [], [1]), 1) == [(0, [0]), (1, [1])]


@pytest.mark.parametrize("authors_per_batch", [0, -1])
def test_author_batch_source_rejects_non_positive_authors_per_batch(
    authors_per_batch: int,
) -> None:
    with pytest.raises(ValueError, match="authors_per_batch"):
        AuthorBatchSource(_posts_dao(), authors_per_batch)


def test_author_batches_reject_a_stream_that_goes_backwards() -> None:
    batches = AuthorBatchSource(_posts_dao([2], [0]), 1).iter_batches()

    with pytest.raises(ValueError, match="not ordered by author_seq"):
        next(batches)


@pytest.mark.parametrize(
    "chunks",
    [([None, 0],), ([0, 1, None],), ([0], [None], [0])],
    ids=["leading-null", "trailing-null", "null-chunk"],
)
def test_author_batches_reject_a_null_author_seq(chunks: tuple[list[int | None], ...]) -> None:
    batches = AuthorBatchSource(_posts_dao(*chunks), 1).iter_batches()

    with pytest.raises(ValueError, match="must not be null"):
        list(batches)


@pytest.mark.parametrize("chunks", [([-1, 0],), ([0], [-3])], ids=["first-chunk", "later-chunk"])
def test_author_batches_reject_a_negative_author_seq(chunks: tuple[list[int], ...]) -> None:
    batches = AuthorBatchSource(_posts_dao(*chunks), 2).iter_batches()

    with pytest.raises(ValueError, match="must not be negative"):
        list(batches)


def test_author_batches_propagate_dao_errors_without_a_partial_group() -> None:
    dao = _posts_dao([0], [1], error_after=OSError("boom"))
    batches = AuthorBatchSource(dao, 1).iter_batches()

    assert next(batches).index == 0
    with pytest.raises(OSError, match="boom"):
        next(batches)


def test_author_batch_index_is_exact_for_large_author_seqs() -> None:
    dao = _posts_dao([2**53, 2**53 + 1, 2**63 - 2, 2**63 - 1])

    assert _author_batches(dao, 2) == [
        (2**52, [2**53, 2**53 + 1]),
        (2**62 - 1, [2**63 - 2, 2**63 - 1]),
    ]


def test_run_pipeline_consumes_author_batches_with_gaps_and_skips_completed() -> None:
    dao = _posts_dao([0, 0, 1], [1, 4], [5, 8])
    store = InMemoryResultStore(completed={2})
    seen: list[int] = []

    def process(batch: Batch) -> BatchResult:
        seen.append(batch.index)
        return BatchResult(index=batch.index, table=batch.table)

    summary = run_pipeline(AuthorBatchSource(dao, 2).iter_batches(), process, store)

    assert seen == [0, 4]
    assert summary == RunSummary(processed=2, skipped=1)
    assert {
        index: result.table["author_seq"].to_pylist() for index, result in store.saved.items()
    } == {
        0: [0, 0, 1, 1],
        4: [8],
    }


def test_author_batches_from_real_dataset(tmp_path: Path) -> None:
    fixtures = Path(__file__).resolve().parents[1] / "data" / "datasets"
    mapping = load_mapping(fixtures / "mapping.json")
    build_dataset(fixtures / "authors.csv", fixtures / "posts.csv", mapping, tmp_path)
    dao = ParquetDAO(tmp_path, batch_size=1)

    batches = [
        (batch.index, batch.table["author_id"].to_pylist())
        for batch in AuthorBatchSource(dao, 1).iter_batches()
    ]

    # a3 (author_seq 2) has no kept posts, so there is no batch 2.
    assert batches == [(0, ["a1", "a1"]), (1, ["a2"])]
