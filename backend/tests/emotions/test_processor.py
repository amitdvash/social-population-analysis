import shutil
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pyarrow as pa
import pytest

from src.config import settings
from src.emotions import processor as processor_module
from src.emotions.constants import EMOTIONS_MODEL, RESULT_SCHEMA, SENTIMENT_MODEL, ModelSpec
from src.emotions.exceptions import ModelUnavailableError, NonFiniteScoreError
from src.emotions.processor import build_processor
from src.shared.analysis import AnalysisParams
from src.shared.text import preprocess
from tests.emotions.fake_models import FakeModel, write_fake_model
from tests.emotions.helpers import (
    EMOTION_COLUMNS,
    SENTIMENT_COLUMNS,
    TOLERANCE,
    make_batch,
    scores_of,
)

PARAMS = AnalysisParams(dataset_id=1)

TEXTS = [
    "w1 w2 w3",
    "hello",
    "w4 " * 40,
    "w5 w6 hello world",
    "w1",
    "world " * 15 + "w2",
    "w3 w3 w3 w1",
    "",
]


def score(texts: list[str]) -> pa.Table:
    return build_processor(PARAMS)(make_batch(texts)).table


def test_one_row_per_post_in_input_order_with_the_result_schema(
    fake_models: tuple[FakeModel, FakeModel],
) -> None:
    table = score(TEXTS)

    assert table.schema.equals(RESULT_SCHEMA)
    assert table.num_columns == 33
    assert table["post_id"].to_pylist() == [f"p{i}" for i in range(len(TEXTS))]
    assert table["author_id"].to_pylist() == [f"a{i % 3}" for i in range(len(TEXTS))]
    assert table["post_id"].null_count == 0
    assert table["author_id"].null_count == 0


def test_batch_index_is_kept(fake_models: tuple[FakeModel, FakeModel]) -> None:
    result = build_processor(PARAMS)(make_batch(TEXTS, index=7))

    assert result.index == 7


def test_scores_match_the_models_and_their_activations(
    fake_models: tuple[FakeModel, FakeModel],
) -> None:
    sentiment, emotions = fake_models
    values = scores_of(score(TEXTS))

    for row, text in enumerate(TEXTS):
        np.testing.assert_allclose(values[row, :3], sentiment.expected(text), atol=TOLERANCE)
        np.testing.assert_allclose(values[row, 3:], emotions.expected(text), atol=TOLERANCE)


def test_sentiment_sums_to_one_and_emotions_are_independent_probabilities(
    fake_models: tuple[FakeModel, FakeModel],
) -> None:
    table = score(TEXTS)
    sentiment = np.column_stack([table[name].to_numpy() for name in SENTIMENT_COLUMNS])
    emotions = np.column_stack([table[name].to_numpy() for name in EMOTION_COLUMNS])

    np.testing.assert_allclose(sentiment.sum(axis=1), 1.0, atol=1e-6)
    assert ((emotions >= 0) & (emotions <= 1)).all()
    assert (emotions.sum(axis=1) > 1.0).any()


def test_a_post_scores_the_same_alone_and_in_any_batch(
    fake_models: tuple[FakeModel, FakeModel],
) -> None:
    process = build_processor(PARAMS)
    long_posts = ["w1 w2 " * 120, "hello " * 250]
    target = "w5 w6 hello"
    alone = scores_of(process(make_batch([target])).table)[0]

    for texts in (
        [target, *long_posts, "w1"],
        [*long_posts, "w1", target],
        [*long_posts] * 6 + [target] + TEXTS,
    ):
        position = texts.index(target)
        together = scores_of(process(make_batch(texts)).table)[position]
        np.testing.assert_allclose(together, alone, atol=TOLERANCE)


def test_the_order_of_the_batch_does_not_change_a_posts_scores(
    fake_models: tuple[FakeModel, FakeModel],
) -> None:
    forward = scores_of(score(TEXTS))
    backward = scores_of(score(TEXTS[::-1]))

    np.testing.assert_allclose(backward[::-1], forward, atol=TOLERANCE)


def test_an_empty_batch_gives_an_empty_table(fake_models: tuple[FakeModel, FakeModel]) -> None:
    table = score([])

    assert table.num_rows == 0
    assert table.schema.equals(RESULT_SCHEMA)


def test_each_model_cuts_a_post_at_its_own_maximum_length(
    fake_models: tuple[FakeModel, FakeModel],
) -> None:
    # Two tokens of every post are the start and end markers.
    emotions_room = EMOTIONS_MODEL.max_length - 2
    sentiment_room = SENTIMENT_MODEL.max_length - 2
    long_post = "w1 " * 600
    same_start_other_end = "w1 " * emotions_room + "w2 " * 300
    same_start_for_sentiment = "w1 " * sentiment_room + "w2 " * 300

    values = scores_of(score([long_post, same_start_other_end, same_start_for_sentiment]))

    emotions_columns = slice(3, None)
    sentiment_columns = slice(0, 3)
    np.testing.assert_allclose(
        values[0, emotions_columns], values[1, emotions_columns], atol=TOLERANCE
    )
    assert np.abs(values[0, sentiment_columns] - values[1, sentiment_columns]).max() > 0.01
    np.testing.assert_allclose(
        values[0, sentiment_columns], values[2, sentiment_columns], atol=TOLERANCE
    )


def test_links_and_mentions_are_replaced_before_scoring(
    fake_models: tuple[FakeModel, FakeModel],
) -> None:
    raw = "w1 https://t.co/abc @someone_else"
    assert preprocess(raw) == "w1 http @user"

    with_link, replaced = scores_of(score([raw, "w1 http @user"]))

    np.testing.assert_allclose(with_link, replaced, atol=TOLERANCE)


def assert_generic_message(error: ModelUnavailableError) -> None:
    # The message is shown to the researcher; the specifics are only logged.
    assert error.message == (
        "The emotion models are not installed correctly on the server. Contact an administrator."
    )


@pytest.mark.parametrize("broken", [SENTIMENT_MODEL, EMOTIONS_MODEL], ids=["sentiment", "emotions"])
def test_a_model_with_other_labels_fails_when_the_processor_is_built(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    broken: ModelSpec,
) -> None:
    monkeypatch.setattr(settings, "models_dir", tmp_path)
    for spec in (SENTIMENT_MODEL, EMOTIONS_MODEL):
        labels = tuple(reversed(spec.labels)) if spec is broken else None
        write_fake_model(tmp_path, spec, labels=labels, seed=1)

    with pytest.raises(ModelUnavailableError) as error:
        build_processor(PARAMS)

    assert_generic_message(error.value)
    assert f"{broken.repository}@{broken.revision} has the labels" in caplog.text
    assert str(tuple(reversed(broken.labels))) in caplog.text


@pytest.mark.parametrize("name", ["config.json", "tokenizer.json", "onnx/model.onnx"])
@pytest.mark.parametrize("broken", [SENTIMENT_MODEL, EMOTIONS_MODEL], ids=["sentiment", "emotions"])
def test_a_missing_file_fails_when_the_processor_is_built(
    fake_models: tuple[FakeModel, FakeModel],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    name: str,
    broken: ModelSpec,
) -> None:
    folder = tmp_path / broken.repository / broken.revision
    (folder / name).unlink()

    with pytest.raises(ModelUnavailableError) as error:
        build_processor(PARAMS)

    assert_generic_message(error.value)
    assert f"{broken.repository}@{broken.revision} is missing {name}" in caplog.text


def test_a_model_of_another_revision_is_not_loaded(
    fake_models: tuple[FakeModel, FakeModel], tmp_path: Path
) -> None:
    folder = tmp_path / SENTIMENT_MODEL.repository / SENTIMENT_MODEL.revision
    shutil.move(folder, folder.with_name("other-revision"))

    with pytest.raises(ModelUnavailableError):
        build_processor(PARAMS)


@pytest.mark.parametrize(
    ("setting", "container_limit", "intra_op"),
    [(3, None, 3), (3, 2, 3), (None, 2, 2), (None, None, 0)],
)
def test_the_thread_setting_reaches_the_session_options(
    fake_models: tuple[FakeModel, FakeModel],
    monkeypatch: pytest.MonkeyPatch,
    setting: int | None,
    container_limit: int | None,
    intra_op: int,
) -> None:
    seen: list[ort.SessionOptions] = []
    real_session = ort.InferenceSession

    def spy(path: str, options: ort.SessionOptions, **kwargs: object) -> ort.InferenceSession:
        seen.append(options)
        return real_session(path, options, **kwargs)

    monkeypatch.setattr(processor_module.ort, "InferenceSession", spy)
    monkeypatch.setattr(settings, "omp_num_threads", setting)
    monkeypatch.setattr(processor_module, "container_cpu_limit", lambda: container_limit)

    build_processor(PARAMS)

    # 0 is onnxruntime's own choice.
    assert [(o.intra_op_num_threads, o.inter_op_num_threads) for o in seen] == [(intra_op, 1)] * 2


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf], ids=["nan", "inf", "-inf"])
@pytest.mark.parametrize("model", [SENTIMENT_MODEL, EMOTIONS_MODEL], ids=["sentiment", "emotions"])
def test_a_batch_with_a_non_finite_score_fails_before_it_is_returned(
    fake_models: tuple[FakeModel, FakeModel],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    bad: float,
    model: ModelSpec,
) -> None:
    real_score = processor_module._ModelScorer.score

    def score_with_one_bad_value(
        scorer: processor_module._ModelScorer, texts: list[str]
    ) -> np.ndarray:
        scores = real_score(scorer, texts)
        if scorer.spec is model:
            scores[1, -1] = bad
        return scores

    monkeypatch.setattr(processor_module._ModelScorer, "score", score_with_one_bad_value)
    process = build_processor(PARAMS)

    with pytest.raises(NonFiniteScoreError) as error:
        process(make_batch(TEXTS, index=4))

    assert error.value.message.endswith("Contact an administrator.")
    assert "Batch 4 has a NaN or infinite score" in caplog.text
