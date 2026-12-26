"""The emotions module's models, labels and result schema.

Imports no ML library, so the API can import it without onnxruntime or tokenizers.
"""

from dataclasses import dataclass
from typing import Literal

import pyarrow as pa

from src.emotions.schemas import EmotionsRunParams, Weighting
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

MODELS = (SENTIMENT_MODEL, EMOTIONS_MODEL)
# The feature's setup job (features/constants.py), which downloads MODELS.
SETUP_JOB_TYPE = "emotions_setup"
# The models the feature's setup installs; a new revision makes the feature need setup again.
MODELS_VERSION = ",".join(f"{model.repository}@{model.revision}" for model in MODELS)

SENTIMENT_COLUMNS = tuple(f"sentiment_{label}" for label in SENTIMENT_MODEL.labels)
EMOTION_COLUMNS = tuple(f"emotion_{label}" for label in EMOTIONS_MODEL.labels)

RESULT_SCHEMA = pa.schema(
    [
        pa.field("post_id", pa.string(), nullable=False),
        pa.field("author_id", pa.string(), nullable=False),
        *(pa.field(name, pa.float32()) for name in SENTIMENT_COLUMNS),
        *(pa.field(name, pa.float32()) for name in EMOTION_COLUMNS),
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

# The rules that turn stored post scores into author and population scores, applied on read
# (ADR 0006, decision 10 and its addendum on periods). Raise the version whenever a rule changes.
AGGREGATION_VERSION = "3"
AUTHOR_RULES = (
    "In each post, an Ekman group scores the highest of its labels and polarity is positive "
    "minus negative; an author scores the mean of their posts."
)
_PERIODS = "Over time, periods are UTC days, weeks from Monday, months or years, and in each period"
AGGREGATION_RULES: dict[Weighting, str] = {
    Weighting.AUTHOR: (
        f"{AUTHOR_RULES} A population scores the mean of its authors, each author counted once; "
        f"authors without a population form a group of their own. {_PERIODS} only the authors "
        "with a post in it count, each with the mean of their posts in it."
    ),
    Weighting.POST: (
        f"{AUTHOR_RULES} A population scores the mean of its posts, each post counted once, so "
        "an author with more posts weighs more; authors without a population form a group of "
        f"their own. {_PERIODS} only the posts in it count."
    ),
}
WEIGHTING_NAMES: dict[Weighting, str] = {
    Weighting.AUTHOR: "Each author counts once",
    Weighting.POST: "Each post counts once",
}
AGGREGATION_STATUS = "Provisional: these rules are pending research validation."

EKMAN_COLUMNS = tuple(f"ekman_{group}" for group in EKMAN_MAPPING)
NEUTRAL_COLUMN = "emotion_neutral"
POLARITY_COLUMN = "polarity"
# The score columns of an author or a population, in the order the API and the files give them.
# neutral belongs to no Ekman group and is shown next to them, once (ADR 0006, decision 10).
SCORE_COLUMNS = (
    *(name for name in EMOTION_COLUMNS if name != NEUTRAL_COLUMN),
    *EKMAN_COLUMNS,
    NEUTRAL_COLUMN,
    *SENTIMENT_COLUMNS,
    POLARITY_COLUMN,
)
