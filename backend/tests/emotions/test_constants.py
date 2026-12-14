import subprocess
import sys
from pathlib import Path

import pyarrow as pa

from src.emotions.constants import (
    EKMAN_MAPPING,
    EMOTION_THRESHOLDS,
    EMOTIONS_MODEL,
    RESULT_SCHEMA,
    SENTIMENT_MODEL,
)


def test_importing_the_constants_loads_no_ml_library() -> None:
    code = (
        "import sys, src.emotions.constants\n"
        "loaded = [m for m in ('onnxruntime', 'tokenizers', 'torch', 'transformers')"
        " if m in sys.modules]\n"
        "assert not loaded, loaded\n"
    )

    backend = Path(__file__).parents[2]
    subprocess.run([sys.executable, "-c", code], check=True, cwd=backend)


def test_result_schema_has_the_ids_and_one_float32_column_per_label() -> None:
    names = RESULT_SCHEMA.names

    assert len(names) == 33
    assert names[:2] == ["post_id", "author_id"]
    assert names[2:5] == [f"sentiment_{label}" for label in SENTIMENT_MODEL.labels]
    assert names[5:] == [f"emotion_{label}" for label in EMOTIONS_MODEL.labels]
    assert all(RESULT_SCHEMA.field(n).type == pa.float32() for n in names[2:])
    assert all(
        RESULT_SCHEMA.field(n).type == pa.string() and not RESULT_SCHEMA.field(n).nullable
        for n in names[:2]
    )


def test_thresholds_and_ekman_mapping_cover_the_emotion_labels() -> None:
    assert list(EMOTION_THRESHOLDS) == list(EMOTIONS_MODEL.labels)
    grouped = [label for group in EKMAN_MAPPING.values() for label in group]
    assert sorted(grouped) == sorted(set(EMOTIONS_MODEL.labels) - {"neutral"})
