from collections.abc import Iterator
from pathlib import Path
from typing import override

import pyarrow as pa
import pytest

from src.datasets.parquet_dao import ParquetDAO
from src.shared.batch_source import ParquetBatchSource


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
