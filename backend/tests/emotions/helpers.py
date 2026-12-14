import numpy as np
import pyarrow as pa

from src.emotions.constants import EMOTIONS_MODEL, SENTIMENT_MODEL
from src.shared.types import Batch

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
