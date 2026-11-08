from collections.abc import Iterator

from src.datasets.parquet_dao import ParquetDAO
from src.shared.types import Batch


class ParquetBatchSource:
    """Streams a dataset's posts from ParquetDAO as Batch objects, in the DAO's order."""

    def __init__(self, dao: ParquetDAO) -> None:
        self._dao = dao

    def iter_batches(self) -> Iterator[Batch]:
        """Yield one Batch per DAO batch, keeping its index and Arrow table unchanged."""
        for index, table in self._dao.iter_post_batches():
            yield Batch(index=index, table=table)
