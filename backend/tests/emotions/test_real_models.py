"""The two real models, scored against fixed expected scores.

Opt-in, because it needs the model files (about 2.5 GB, 3.4 GiB of memory). Run it by hand
before merging an upgrade of onnxruntime or tokenizers (docs/adr/emotions-module.md,
decision 9):

    MODELS_DIR=<models folder> uv run pytest -m real_models tests/emotions/test_real_models.py
"""

import json
from pathlib import Path

import numpy as np
import pytest

from src.emotions.processor import build_processor
from src.shared.analysis import AnalysisParams
from src.shared.pipeline import Processor
from tests.emotions.helpers import TOLERANCE, make_batch, scores_of

pytestmark = pytest.mark.real_models

EXPECTED = json.loads((Path(__file__).parent / "real_model_scores.json").read_text("utf-8"))
POSTS: list[str] = EXPECTED["posts"]
EXPECTED_SCORES = np.hstack([EXPECTED["sentiment"], EXPECTED["emotions"]])


@pytest.fixture(scope="module")
def process() -> Processor:
    return build_processor(AnalysisParams(dataset_id=1))


def score(process: Processor, texts: list[str]) -> np.ndarray:
    return scores_of(process(make_batch(texts)).table)


def test_scores_match_the_reference_implementation(process: Processor) -> None:
    np.testing.assert_allclose(score(process, POSTS), EXPECTED_SCORES, atol=TOLERANCE, rtol=0)


def test_a_post_scores_the_same_alone_and_in_another_batch(process: Processor) -> None:
    reversed_scores = score(process, POSTS[::-1])[::-1]
    np.testing.assert_allclose(reversed_scores, EXPECTED_SCORES, atol=TOLERANCE, rtol=0)
    for position, text in enumerate(POSTS):
        alone = score(process, [text])[0]
        np.testing.assert_allclose(alone, EXPECTED_SCORES[position], atol=TOLERANCE, rtol=0)
