from collections.abc import Callable, Mapping
from typing import Protocol

import numpy as np
import pyarrow as pa

from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping
from src.emotions.constants import EMOTION_COLUMNS, RESULT_SCHEMA, SENTIMENT_COLUMNS
from src.emotions.schemas import EmotionsRunParams
from src.jobs.models import Job
from src.shared.analysis import PopulationChoice
from src.shared.pipeline import Processor
from src.shared.types import Batch, BatchResult

TOLERANCE = 1e-4  # docs/adr/emotions-module.md, decision 8


def make_batch(texts: list[str], index: int = 0) -> Batch:
    table = pa.table(
        {
            "post_id": [f"p{i}" for i in range(len(texts))],
            "author_id": [f"a{i % 3}" for i in range(len(texts))],
            "text": texts,
        }
    )
    return Batch(index=index, table=table)


def scores_of(table: pa.Table) -> np.ndarray:
    names = SENTIMENT_COLUMNS + EMOTION_COLUMNS
    return np.column_stack([table[name].to_numpy() for name in names])


# Posts by post_id: their author and the scores to store for them; a column not given is 0.
ScoredPosts = Mapping[str, tuple[str, Mapping[str, float]]]
# The times of posts, by post_id, as the posts file gives them.
PostTimes = Mapping[str, str]


class RunScored(Protocol):
    """The run_scored fixture: upload authors and posts, and run emotions storing their scores."""

    def __call__(
        self,
        authors_csv: bytes,
        posts: ScoredPosts,
        created_at: PostTimes | None = None,
        populations: list[PopulationChoice] | None = None,
    ) -> Job: ...


MISSING_JOB_ID = 999_999

# Two populations, given out of the order of their authors' ids, and two authors without one.
# x9 has no post, so no score.
CAMP_AUTHORS = b"author_id,camp\nz1,alpha\na1,beta\na2,beta\nx9,beta\nn1,\nn2,\n"
CAMP_POSTS: ScoredPosts = {
    "p1": ("z1", {"emotion_joy": 0.2, "sentiment_positive": 0.7, "sentiment_negative": 0.1}),
    "p2": ("a1", {"emotion_joy": 0.9}),
    "p3": ("a1", {"emotion_joy": 0.9}),
    "p4": ("a1", {"emotion_joy": 0.9}),
    "p5": ("a2", {"emotion_joy": 0.1}),
    "p6": ("n1", {"emotion_joy": 0.4}),
    "p7": ("n1", {"emotion_joy": 0.8}),
    "p8": ("n2", {"emotion_amusement": 0.5}),
}

# Times for CAMP_POSTS around Monday 30/11/2026, with a Sunday-Monday and a month boundary.
# p4 is posted on 1/12 in Israel but on 30/11 in UTC, and p6 and p7 straddle UTC midnight.
CAMP_TIMES: PostTimes = {
    "p1": "2026-11-29T10:00:00Z",
    "p2": "2026-11-30T00:00:00Z",
    "p3": "2026-12-01T09:00:00+02:00",
    "p4": "2026-12-01T01:30:00+02:00",
    "p5": "2026-12-02T12:00:00Z",
    "p6": "2026-11-29T23:59:59Z",
    "p7": "2026-11-30T00:00:01Z",
    "p8": "2026-12-02T08:00:00Z",
}

POPULATION_MAPPING = ColumnMapping(
    authors=AuthorColumnMapping(author_id="author_id", population="camp"),
    posts=PostColumnMapping(post_id="id", author_id="author", text="body", created_at="created"),
)


def posts_csv(posts: ScoredPosts, created_at: PostTimes | None = None) -> bytes:
    """The posts file; a post not in created_at is given a time in 2001, in the order of posts."""
    times = created_at or {}
    lines = ["id,author,body,created"] + [
        f"{post_id},{author_id},Text of {post_id},{times.get(post_id, 1_000_000_000 + i)}"
        for i, (post_id, (author_id, _)) in enumerate(posts.items())
    ]
    return "\n".join(lines).encode()


def storing(posts: ScoredPosts) -> Callable[[EmotionsRunParams], Processor]:
    """A build_processor that stores the given scores for each post instead of running models."""

    def build(params: EmotionsRunParams) -> Processor:
        def process(batch: Batch) -> BatchResult:
            post_ids = batch.table["post_id"].to_pylist()
            columns: dict[str, pa.Array | pa.ChunkedArray] = {
                "post_id": batch.table["post_id"],
                "author_id": batch.table["author_id"],
            }
            for name in SENTIMENT_COLUMNS + EMOTION_COLUMNS:
                values = [posts[post_id][1].get(name, 0.0) for post_id in post_ids]
                columns[name] = pa.array(values, pa.float32())
            return BatchResult(index=batch.index, table=pa.table(columns, schema=RESULT_SCHEMA))

        return process

    return build
