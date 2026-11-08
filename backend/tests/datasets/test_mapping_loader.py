import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.datasets.ingestion import build_dataset
from src.datasets.mapping_loader import load_mapping
from src.datasets.types import AuthorColumnMapping, ColumnMapping, PostColumnMapping

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"


def test_load_mapping_parses_a_valid_file() -> None:
    mapping = load_mapping(FIXTURES / "mapping.json")

    assert mapping == ColumnMapping(
        authors=AuthorColumnMapping(
            author_id="author_id", username="username", metadata_columns=["mbti"]
        ),
        posts=PostColumnMapping(
            post_id="id",
            author_id="author",
            text="body",
            created_at="created_utc",
            lang="lang",
            metadata_columns=["subreddit"],
        ),
    )


def test_load_mapping_rejects_a_file_missing_a_required_field(tmp_path: Path) -> None:
    bad_mapping = tmp_path / "mapping.json"
    bad_mapping.write_text(
        json.dumps({"authors": {"author_id": "author_id"}, "posts": {"post_id": "id"}})
    )

    with pytest.raises(ValidationError):
        load_mapping(bad_mapping)


def test_load_mapping_works_with_build_dataset(tmp_path: Path) -> None:
    mapping = load_mapping(FIXTURES / "mapping.json")

    report = build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", mapping, tmp_path)

    assert report.posts_kept == 3
