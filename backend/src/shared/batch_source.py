from collections.abc import Iterator

import pyarrow as pa
import pyarrow.compute as pc

from src.datasets.parquet_dao import ParquetDAO
from src.shared.post_selection import EVERY_POST, PostSelection
from src.shared.types import Batch


class PostBatchSource:
    """Streams a dataset's selected posts from ParquetDAO as Batch objects, in the DAO's order.

    The indexes count the batches of the selected posts only.
    """

    def __init__(self, dao: ParquetDAO, selection: PostSelection = EVERY_POST) -> None:
        self._dao = dao
        self._selection = selection

    def iter_batches(self) -> Iterator[Batch]:
        """Yield one Batch per DAO batch, keeping its index and Arrow table unchanged."""
        for index, table in self._dao.iter_post_batches(self._selection):
            yield Batch(index=index, table=table)


class AuthorBatchSource:
    """Streams a dataset's posts as Batches of whole authors, authors_per_batch authors each.

    The index is author_seq // authors_per_batch, so it depends only on the dataset, not on how
    the DAO chunks the stream. An index none of whose authors has a selected post yields no
    Batch.
    """

    def __init__(
        self, dao: ParquetDAO, authors_per_batch: int, selection: PostSelection = EVERY_POST
    ) -> None:
        if authors_per_batch <= 0:
            raise ValueError(f"authors_per_batch must be positive, got {authors_per_batch}")
        self._dao = dao
        self._authors_per_batch = authors_per_batch
        self._selection = selection

    def num_batches(self) -> int:
        """Return how many Batches iter_batches yields: one per index with an author to analyze.

        A selection's chosen authors must each have a post its filters keep.
        """
        author_seqs = self._selection.author_seqs
        if author_seqs is None:
            author_seqs = [
                author_seq
                for author_seq, _ in self._dao.list_author_populations(self._selection.post_filters)
            ]
        return len({author_seq // self._authors_per_batch for author_seq in author_seqs})

    def iter_batches(self) -> Iterator[Batch]:
        """Relies on post_seq order, which ingestion makes contiguous per author."""
        current: int | None = None
        pending: list[pa.Table] = []
        for _, chunk in self._dao.iter_post_batches(self._selection):
            author_seqs = chunk["author_seq"].combine_chunks()
            groups = pc.run_end_encode(pc.divide(author_seqs, self._authors_per_batch))
            start = 0
            for group, end in zip(
                groups.values.to_pylist(), groups.run_ends.to_pylist(), strict=True
            ):
                if group != current:
                    if current is not None:
                        if group < current:
                            raise ValueError(
                                f"posts are not ordered by author_seq: group {group} "
                                f"follows group {current}"
                            )
                        yield Batch(index=current, table=pa.concat_tables(pending))
                    current, pending = group, []
                pending.append(chunk.slice(start, end - start))
                start = end
        if current is not None:
            yield Batch(index=current, table=pa.concat_tables(pending))
