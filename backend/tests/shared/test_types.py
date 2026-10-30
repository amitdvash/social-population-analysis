import pytest
from pydantic import ValidationError

from src.shared.types import TextRecord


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
