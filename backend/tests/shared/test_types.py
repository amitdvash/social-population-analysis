import pyarrow as pa
import pytest
from pydantic import ValidationError

from src.shared.types import Batch, TextRecord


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
