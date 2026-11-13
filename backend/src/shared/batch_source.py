from collections.abc import Iterator

import pyarrow as pa
import pyarrow.compute as pc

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


class AuthorBatchSource:
    """Streams a dataset's posts as Batches of whole authors, authors_per_batch authors each.

    The index is author_seq // authors_per_batch, so it depends only on the dataset, not on how
    the DAO chunks the stream. An index whose authors all have no posts yields no Batch.
    """

    def __init__(self, dao: ParquetDAO, authors_per_batch: int) -> None:
        if authors_per_batch <= 0:
            raise ValueError(f"authors_per_batch must be positive, got {authors_per_batch}")
        self._dao = dao
        self._authors_per_batch = authors_per_batch

    def iter_batches(self) -> Iterator[Batch]:
        """Yield one Batch per author group, once the stream has moved past that group.

        Relies on the DAO streaming posts in post_seq order, which ingestion makes contiguous
        per author, so one scan regroups the whole dataset.

        Raises:
            ValueError: If an author_seq is null or negative, or the stream is not ordered by
                author_seq.
        """
        current: int | None = None
        pending: list[pa.Table] = []
        for _, chunk in self._dao.iter_post_batches():
            author_seqs = chunk["author_seq"].combine_chunks()
            # Ingestion never writes these. A null group would be confused with "no group yet"
            # and dropped, and Arrow's divide truncates toward zero, misgrouping negatives.
            if author_seqs.null_count:
                raise ValueError("author_seq must not be null")
            smallest = pc.min(author_seqs).as_py()
            if smallest is not None and smallest < 0:
                raise ValueError(f"author_seq must not be negative, got {smallest}")
            groups = pc.run_end_encode(pc.divide(author_seqs, self._authors_per_batch))
            start = 0
            for group, end in zip(
                groups.values.to_pylist(), groups.run_ends.to_pylist(), strict=True
            ):
                if group != current:
                    if current is not None:
                        # A lower index would be yielded twice, and run_pipeline would skip
                        # the second one as already complete, silently dropping its posts.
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
