"""Scores posts with the sentiment and the emotions model, on CPU, through onnxruntime."""

import json
import logging
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pyarrow as pa
from tokenizers import Tokenizer

from src.config import settings
from src.emotions.constants import (
    EMOTIONS_MODEL,
    ONNX_FILE,
    RESULT_SCHEMA,
    SENTIMENT_MODEL,
    ModelSpec,
)
from src.emotions.exceptions import ModelUnavailableError, NonFiniteScoreError
from src.shared.analysis import AnalysisParams
from src.shared.cpu import container_cpu_limit
from src.shared.pipeline import Processor
from src.shared.text import preprocess
from src.shared.types import Batch, BatchResult

logger = logging.getLogger(__name__)

# Posts of similar length run together, which reduces padding; measured in ADR 0006.
MICRO_BATCH_SIZE = 8


class _ModelScorer:
    def __init__(self, spec: ModelSpec, models_dir: Path, threads: int | None) -> None:
        self.spec = spec
        folder = models_dir / spec.repository / spec.revision
        config_path, tokenizer_path, onnx_path = (
            self._file(folder, name) for name in ("config.json", "tokenizer.json", ONNX_FILE)
        )
        config = json.loads(config_path.read_text(encoding="utf-8"))
        labels = tuple(config["id2label"][str(i)] for i in range(len(config["id2label"])))
        if labels != spec.labels:
            logger.error(
                "%s@%s has the labels %s, expected %s",
                spec.repository,
                spec.revision,
                labels,
                spec.labels,
            )
            raise ModelUnavailableError()
        self.pad_id = int(config["pad_token_id"])
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(spec.max_length)
        options = ort.SessionOptions()
        # onnxruntime reads neither OMP_NUM_THREADS nor the container's CPU limit, so without
        # this it would use one thread per core of the whole machine.
        if threads is not None:
            options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(onnx_path), options, providers=["CPUExecutionProvider"]
        )

    def _file(self, folder: Path, name: str) -> Path:
        path = folder / name
        if not path.is_file():
            logger.error(
                "%s@%s is missing %s in the models folder",
                self.spec.repository,
                self.spec.revision,
                name,
            )
            raise ModelUnavailableError()
        return path

    def score(self, texts: list[str]) -> np.ndarray:
        """Probabilities, one row per text in the order given, one column per label."""
        ids = [encoding.ids for encoding in self.tokenizer.encode_batch(texts)]
        order = sorted(range(len(ids)), key=lambda i: len(ids[i]))
        scores = np.empty((len(ids), len(self.spec.labels)), dtype=np.float32)
        for start in range(0, len(order), MICRO_BATCH_SIZE):
            chunk = order[start : start + MICRO_BATCH_SIZE]
            scores[chunk] = self._probabilities(self._logits([ids[i] for i in chunk]))
        return scores

    def _logits(self, ids: list[list[int]]) -> np.ndarray:
        width = max(len(tokens) for tokens in ids)
        input_ids = np.full((len(ids), width), self.pad_id, dtype=np.int64)
        attention_mask = np.zeros((len(ids), width), dtype=np.int64)
        for row, tokens in enumerate(ids):
            input_ids[row, : len(tokens)] = tokens
            attention_mask[row, : len(tokens)] = 1
        feeds = {"input_ids": input_ids, "attention_mask": attention_mask}
        return np.asarray(self.session.run(["logits"], feeds)[0])

    def _probabilities(self, logits: np.ndarray) -> np.ndarray:
        x = logits.astype(np.float64)
        if self.spec.activation == "sigmoid":
            return (1 / (1 + np.exp(-x))).astype(np.float32)
        exp = np.exp(x - x.max(axis=1, keepdims=True))
        return (exp / exp.sum(axis=1, keepdims=True)).astype(np.float32)


def build_processor(params: AnalysisParams) -> Processor:
    """Load both models once and return the function that scores a batch of posts.

    Raises:
        ModelUnavailableError: A model file is missing, or a model's labels are not the
            ones in `constants.py`.
    """
    threads = settings.omp_num_threads or container_cpu_limit()
    sentiment = _ModelScorer(SENTIMENT_MODEL, settings.models_dir, threads)
    emotions = _ModelScorer(EMOTIONS_MODEL, settings.models_dir, threads)

    def process(batch: Batch) -> BatchResult:
        table = batch.table
        texts = [preprocess(text) for text in table["text"].to_pylist()]
        sentiment_scores = sentiment.score(texts)
        emotion_scores = emotions.score(texts)
        columns: dict[str, pa.Array | pa.ChunkedArray | np.ndarray] = {
            "post_id": table["post_id"],
            "author_id": table["author_id"],
        }
        for i, label in enumerate(SENTIMENT_MODEL.labels):
            columns[f"sentiment_{label}"] = sentiment_scores[:, i]
        for i, label in enumerate(EMOTIONS_MODEL.labels):
            columns[f"emotion_{label}"] = emotion_scores[:, i]
        _refuse_non_finite(batch.index, sentiment_scores, emotion_scores)
        return BatchResult(index=batch.index, table=pa.table(columns, schema=RESULT_SCHEMA))

    return process


def _refuse_non_finite(index: int, *scores: np.ndarray) -> None:
    """Fail the batch, before it is saved, if a score is NaN or infinite.

    A population's post-weighted mean divides by its post count (ADR 0006, decision 10), so
    every stored post must have every score.
    """
    for values in scores:
        if not np.isfinite(values).all():
            logger.error("Batch %d has a NaN or infinite score", index)
            raise NonFiniteScoreError()
