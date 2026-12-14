"""The emotions module's models, labels and result schema.

Imports no ML library, so the API can import it without onnxruntime or tokenizers.
"""

from dataclasses import dataclass
from typing import Literal

import pyarrow as pa

from src.emotions.schemas import EmotionsRunParams
from src.shared.analysis import AnalysisModule

# The weights file inside each model repository.
ONNX_FILE = "onnx/model.onnx"


@dataclass(frozen=True)
class ModelSpec:
    repository: str  # <org>/<name>, as on Hugging Face and in the models folder
    revision: str
    labels: tuple[str, ...]  # in the model's output order
    max_length: int  # tokens; the length it was trained on, longer posts are cut at the end
    activation: Literal["softmax", "sigmoid"]  # one class, or independent labels


SENTIMENT_MODEL = ModelSpec(
    repository="Horizon-Labs/multilingual-sentiment-base",
    revision="527798bdff86b0e3edf1df2a61361879ca41e7ec",
    labels=("negative", "neutral", "positive"),
    max_length=512,
    activation="softmax",
)

EMOTIONS_MODEL = ModelSpec(
    repository="Horizon-Labs/multilingual-emotions-base",
    revision="e45e74a580a979d0be0fa6e2576da93e3ce759d2",
    labels=(
        "admiration",
        "amusement",
        "anger",
        "annoyance",
        "approval",
        "caring",
        "confusion",
        "curiosity",
        "desire",
        "disappointment",
        "disapproval",
        "disgust",
        "embarrassment",
        "excitement",
        "fear",
        "gratitude",
        "grief",
        "joy",
        "love",
        "nervousness",
        "optimism",
        "pride",
        "realization",
        "relief",
        "remorse",
        "sadness",
        "surprise",
        "neutral",
    ),
    max_length=256,
    activation="sigmoid",
)

RESULT_SCHEMA = pa.schema(
    [
        pa.field("post_id", pa.string(), nullable=False),
        pa.field("author_id", pa.string(), nullable=False),
        *(pa.field(f"sentiment_{label}", pa.float32()) for label in SENTIMENT_MODEL.labels),
        *(pa.field(f"emotion_{label}", pa.float32()) for label in EMOTIONS_MODEL.labels),
    ]
)

MODULE = AnalysisModule(
    name="emotions",
    version="1",
    params_model=EmotionsRunParams,
    batch_unit="POST",
    batch_size=256,
    result_schema=RESULT_SCHEMA,
)

# thresholds.json and ekman_mapping.json of EMOTIONS_MODEL at its revision, copied as they
# are: the API derives views from the stored probabilities (#125) and has no model files.
# The thresholds were tuned on English GoEmotions validation.
EMOTION_THRESHOLDS: dict[str, float] = {
    "admiration": 0.34,
    "amusement": 0.32,
    "anger": 0.32,
    "annoyance": 0.14,
    "approval": 0.22,
    "caring": 0.2,
    "confusion": 0.2,
    "curiosity": 0.34,
    "desire": 0.32,
    "disappointment": 0.18,
    "disapproval": 0.26,
    "disgust": 0.38,
    "embarrassment": 0.38,
    "excitement": 0.3,
    "fear": 0.26,
    "gratitude": 0.5,
    "grief": 0.54,
    "joy": 0.28,
    "love": 0.3,
    "nervousness": 0.08,
    "optimism": 0.44,
    "pride": 0.16,
    "realization": 0.14,
    "relief": 0.06,
    "remorse": 0.28,
    "sadness": 0.3,
    "surprise": 0.4,
    "neutral": 0.32,
}

EKMAN_MAPPING: dict[str, tuple[str, ...]] = {
    "anger": (
        "anger",
        "annoyance",
        "disapproval",
    ),
    "disgust": ("disgust",),
    "fear": (
        "fear",
        "nervousness",
    ),
    "joy": (
        "joy",
        "amusement",
        "approval",
        "excitement",
        "gratitude",
        "love",
        "optimism",
        "relief",
        "pride",
        "admiration",
        "desire",
        "caring",
    ),
    "sadness": (
        "sadness",
        "disappointment",
        "embarrassment",
        "grief",
        "remorse",
    ),
    "surprise": (
        "surprise",
        "realization",
        "confusion",
        "curiosity",
    ),
}
