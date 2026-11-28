import pyarrow as pa
import pytest
from pydantic import ValidationError

from src.shared.types import Batch, BatchResult, RunMetadata, RunSummary, TextRecord


def test_text_record_keeps_its_fields() -> None:
    record = TextRecord(post_id="p1", author_id="a1", text="hello")

    assert record.post_id == "p1"
    assert record.author_id == "a1"
    assert record.text == "hello"


def test_text_record_is_immutable() -> None:
    record = TextRecord(post_id="p1", author_id="a1", text="hello")

    with pytest.raises(ValidationError):
        record.text = "changed"


def test_text_record_requires_every_field() -> None:
    with pytest.raises(ValidationError):
        TextRecord.model_validate({"post_id": "p1", "author_id": "a1"})


def _posts_table() -> pa.Table:
    return pa.table({"post_id": ["p1"], "author_id": ["a1"], "text": ["hi"]})


def test_batch_keeps_its_fields() -> None:
    table = _posts_table()

    batch = Batch(index=0, table=table)

    assert batch.index == 0
    assert batch.table is table


def test_batch_rejects_negative_index() -> None:
    with pytest.raises(ValidationError):
        Batch(index=-1, table=_posts_table())


@pytest.mark.parametrize("index", [True, "3"])
def test_batch_rejects_non_int_index(index: object) -> None:
    with pytest.raises(ValidationError):
        Batch.model_validate({"index": index, "table": _posts_table()})


def test_batch_rejects_non_table() -> None:
    with pytest.raises(ValidationError):
        Batch.model_validate({"index": 0, "table": [{"post_id": "p1"}]})


def test_batch_is_immutable() -> None:
    batch = Batch(index=0, table=_posts_table())

    with pytest.raises(ValidationError):
        batch.index = 1
    with pytest.raises(ValidationError):
        batch.table = _posts_table()


def test_batch_requires_every_field() -> None:
    with pytest.raises(ValidationError):
        Batch.model_validate({"index": 0})


def test_batch_result_keeps_its_fields() -> None:
    table = _posts_table()

    result = BatchResult(index=0, table=table)

    assert result.index == 0
    assert result.table is table


def test_batch_result_rejects_negative_index() -> None:
    with pytest.raises(ValidationError):
        BatchResult(index=-1, table=_posts_table())


@pytest.mark.parametrize("index", [True, "3"])
def test_batch_result_rejects_non_int_index(index: object) -> None:
    with pytest.raises(ValidationError):
        BatchResult.model_validate({"index": index, "table": _posts_table()})


def test_batch_result_rejects_non_table() -> None:
    with pytest.raises(ValidationError):
        BatchResult.model_validate({"index": 0, "table": [{"post_id": "p1"}]})


def test_run_summary_keeps_its_counts() -> None:
    summary = RunSummary(processed=3, skipped=1)

    assert summary.processed == 3
    assert summary.skipped == 1
    with pytest.raises(ValidationError):
        summary.processed = 4


@pytest.mark.parametrize(
    "invalid",
    [{"processed": -1}, {"skipped": -1}, {"processed": True}, {"skipped": "2"}],
)
def test_run_summary_rejects_invalid_counts(invalid: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RunSummary.model_validate({"processed": 0, "skipped": 0} | invalid)


_AUTHOR_RUN = {
    "dataset_id": "sample-v1",
    "batch_unit": "AUTHOR",
    "batch_size": 1000,
    "authors_per_batch": 1,
    "processor_id": "echo-v1",
}


def test_run_metadata_keeps_its_fields() -> None:
    metadata = RunMetadata.model_validate(_AUTHOR_RUN)

    assert metadata.model_dump() == _AUTHOR_RUN
    with pytest.raises(ValidationError):
        metadata.batch_size = 1


def test_run_metadata_for_post_has_no_authors_per_batch() -> None:
    metadata = RunMetadata.model_validate(
        _AUTHOR_RUN | {"batch_unit": "POST", "authors_per_batch": None}
    )

    assert metadata.authors_per_batch is None


@pytest.mark.parametrize(
    "invalid",
    [
        {"batch_unit": "POST"},
        {"authors_per_batch": None},
        {"authors_per_batch": 0},
        {"batch_size": 0},
        {"batch_size": True},
        {"batch_unit": "USER"},
        {"dataset_id": ""},
        {"processor_id": ""},
    ],
)
def test_run_metadata_rejects_invalid_fields(invalid: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RunMetadata.model_validate(_AUTHOR_RUN | invalid)
