from collections.abc import Callable, Mapping

import numpy as np
import pyarrow as pa

from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping
from src.emotions.constants import EMOTIONS_MODEL, RESULT_SCHEMA, SENTIMENT_MODEL
from src.emotions.schemas import EmotionsRunParams
from src.jobs.models import Job
from src.shared.pipeline import Processor
from src.shared.types import Batch, BatchResult

TOLERANCE = 1e-4  # docs/adr/emotions-module.md, decision 8
SENTIMENT_COLUMNS = [f"sentiment_{label}" for label in SENTIMENT_MODEL.labels]
EMOTION_COLUMNS = [f"emotion_{label}" for label in EMOTIONS_MODEL.labels]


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
# The run_scored fixture: upload authors and posts, and run emotions storing their scores.
RunScored = Callable[[bytes, ScoredPosts], Job]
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

POPULATION_MAPPING = ColumnMapping(
    authors=AuthorColumnMapping(author_id="author_id", population="camp"),
    posts=PostColumnMapping(post_id="id", author_id="author", text="body", created_at="created"),
)


def posts_csv(posts: ScoredPosts) -> bytes:
    lines = ["id,author,body,created"] + [
        f"{post_id},{author_id},Text of {post_id},{1_000_000_000 + i}"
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
