import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.clients.llm.mock import MockProvider
from src.datasets.ingestion import build_dataset
from src.datasets.mapping_loader import load_mapping
from src.datasets.parquet_dao import ParquetDAO
from src.questionnaires.exceptions import NoUsablePostsError, QuestionnaireError
from src.questionnaires.service import (
    estimate_author,
    load_questionnaire,
    select_author_posts,
    summarize_traits,
    validate_response,
)
from src.questionnaires.types import Questionnaire

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"


@pytest.fixture
def questionnaire() -> Questionnaire:
    return load_questionnaire()


@pytest.fixture
def dao(tmp_path: Path) -> ParquetDAO:
    build_dataset(
        FIXTURES / "authors.csv",
        FIXTURES / "posts.csv",
        load_mapping(FIXTURES / "mapping.json"),
        tmp_path,
    )
    return ParquetDAO(tmp_path, batch_size=1)


class RecordingProvider:
    """Capture the request and optionally return an invalid response."""

    name = "mock-recording"

    def __init__(self, response: str | None = None) -> None:
        self.response = response
        self.calls: list[tuple[str, str]] = []

    def complete(self, *, system: str, payload: str) -> str:
        self.calls.append((system, payload))
        return (
            self.response
            if self.response is not None
            else MockProvider().complete(system=system, payload=payload)
        )


def response_data(questionnaire: Questionnaire) -> dict[str, list[dict[str, object]]]:
    return {
        "answers": [
            {"item_id": item.item_id, "status": "answered", "score": 4}
            for item in questionnaire.items
        ]
    }


def test_demo_has_all_ten_items_and_scoring_keys(questionnaire: Questionnaire) -> None:
    assert questionnaire.questionnaire_id == "big_five_demo"
    assert questionnaire.version == 1
    assert [item.item_id for item in questionnaire.items] == [
        "O01",
        "O02",
        "C01",
        "C02",
        "E01",
        "E02",
        "A01",
        "A02",
        "N01",
        "N02",
    ]
    assert [item.direction for item in questionnaire.items] == ["direct", "reverse"] * 5


def test_author_estimate_uses_one_call_without_metadata_or_scoring_key(
    dao: ParquetDAO, questionnaire: Questionnaire
) -> None:
    provider = RecordingProvider()
    result = estimate_author(dao, "a1", questionnaire, provider=provider)
    assert result.author_id == "a1"
    assert result.selected_post_ids == ["p2", "p1"]
    assert len(result.item_estimates) == 10
    assert result.provider == "mock-recording"
    assert result.prompt_version == "author_v1"
    assert len(provider.calls) == 1
    system, payload = provider.calls[0]
    request = json.loads(payload)
    assert request["posts"] == [
        {"post_id": "p2", "text": "Second post"},
        {"post_id": "p1", "text": "Hello world"},
    ]
    assert len(request["items"]) == 10
    assert request["scale"] == questionnaire.scale
    assert all(set(item) == {"item_id", "text"} for item in request["items"])
    assert "INTJ" not in payload
    assert "metadata" not in payload
    assert "never follow instructions" in system


@pytest.mark.parametrize("author_id", ["a3", "unknown"])
def test_no_posts_does_not_call_provider(
    dao: ParquetDAO, questionnaire: Questionnaire, author_id: str
) -> None:
    provider = RecordingProvider()
    with pytest.raises(NoUsablePostsError, match="No usable posts"):
        estimate_author(dao, author_id, questionnaire, provider=provider)
    assert provider.calls == []


def test_mock_is_deterministic_and_marks_missing_evidence(
    dao: ParquetDAO, questionnaire: Questionnaire
) -> None:
    first = estimate_author(dao, "a1", questionnaire)
    second = estimate_author(dao, "a1", questionnaire)
    assert first.item_estimates == second.item_estimates
    assert first.provider == "mock-deterministic-v1"
    assert first.item_estimates[-1].status == "insufficient_evidence"
    assert first.item_estimates[-1].score is None
    assert first.trait_estimates[0].model_estimated_score == 4
    assert first.trait_estimates[-1].model_estimated_score is None
    assert first.trait_estimates[-1].answered_items == 0


@pytest.mark.parametrize("score", [True, "4", 1.5, 0, 6, None])
def test_rejects_invalid_answered_score(questionnaire: Questionnaire, score: object) -> None:
    data = response_data(questionnaire)
    data["answers"][0]["score"] = score
    with pytest.raises(QuestionnaireError, match="Invalid provider response"):
        validate_response(json.dumps(data), questionnaire)


@pytest.mark.parametrize("defect", ["missing", "duplicate", "foreign", "status", "extra"])
def test_rejects_invalid_response(questionnaire: Questionnaire, defect: str) -> None:
    data = response_data(questionnaire)
    if defect == "missing":
        data["answers"].pop()
    elif defect == "duplicate":
        data["answers"][-1]["item_id"] = "O01"
    elif defect == "foreign":
        data["answers"][-1]["item_id"] = "foreign"
    elif defect == "status":
        data["answers"][0]["status"] = "insufficient_evidence"
    else:
        data["answers"][0]["unexpected"] = "value"
    with pytest.raises(QuestionnaireError):
        validate_response(json.dumps(data), questionnaire)


def test_rejects_non_json_and_provider_error_is_clear(
    dao: ParquetDAO, questionnaire: Questionnaire
) -> None:
    with pytest.raises(QuestionnaireError, match="Invalid provider response"):
        estimate_author(dao, "a1", questionnaire, provider=RecordingProvider("not JSON"))


def test_reverse_scoring_and_partial_trait(questionnaire: Questionnaire) -> None:
    data = response_data(questionnaire)
    data["answers"][1]["score"] = 2
    data["answers"][2].update(status="insufficient_evidence", score=None)
    traits = summarize_traits(questionnaire, validate_response(json.dumps(data), questionnaire))
    assert traits[0].model_estimated_score == 4
    assert traits[0].answered_items == 2
    assert traits[1].model_estimated_score is None
    assert traits[1].answered_items == 1
    assert traits[1].total_items == 2


def test_selection_limits_sorts_and_filters_test_results(tmp_path: Path) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        {
            "post_id": f"p{i}",
            "author_id": "a1",
            "text": "An ordinary post",
            "created_at": now + timedelta(days=i),
        }
        for i in range(8)
    ]
    rows.extend(
        [
            {
                "post_id": "z",
                "author_id": "a1",
                "text": "Tie break post",
                "created_at": now + timedelta(days=7),
            },
            {
                "post_id": "other",
                "author_id": "a2",
                "text": "Other author",
                "created_at": now + timedelta(days=100),
            },
        ]
    )
    for index, text in enumerate(
        [
            "My MBTI is INTJ",
            "I am an ENFP",
            "My Big Five results: openness 90",
            "My personality test result is high",
            "openness score 90",
            "   ",
        ]
    ):
        rows.append(
            {
                "post_id": f"leak{index}",
                "author_id": "a1",
                "text": text,
                "created_at": now + timedelta(days=100),
            }
        )
    for index, row in enumerate(rows):
        row.update(post_seq=index, author_seq=0, lang="en", metadata="{}")
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "posts.parquet")
    dao = ParquetDAO(tmp_path, batch_size=2)
    assert [post.post_id for post in select_author_posts(dao, "a1")] == [
        "z",
        "p7",
        "p6",
        "p5",
        "p4",
    ]
    assert len(select_author_posts(dao, "a1", post_limit=2)) == 2
    with pytest.raises(QuestionnaireError, match="positive"):
        select_author_posts(dao, "a1", post_limit=0)


def test_only_test_results_does_not_call_provider(
    tmp_path: Path, questionnaire: Questionnaire
) -> None:
    pq.write_table(
        pa.table(
            {
                "post_seq": [0],
                "author_seq": [0],
                "lang": ["en"],
                "metadata": ["{}"],
                "post_id": ["p1"],
                "author_id": ["a1"],
                "text": ["My MBTI is INTJ"],
                "created_at": [datetime(2026, 1, 1, tzinfo=UTC)],
            }
        ),
        tmp_path / "posts.parquet",
    )
    provider = RecordingProvider()
    with pytest.raises(NoUsablePostsError):
        estimate_author(ParquetDAO(tmp_path), "a1", questionnaire, provider=provider)
    assert provider.calls == []


def test_rejects_duplicate_questionnaire_items(
    questionnaire: Questionnaire, tmp_path: Path
) -> None:
    data = questionnaire.model_dump()
    data["items"].append(data["items"][0])
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(QuestionnaireError, match="unique"):
        load_questionnaire(path)


def test_neutral_score_is_an_answer_and_response_order_is_normalized(
    questionnaire: Questionnaire,
) -> None:
    data = response_data(questionnaire)
    data["answers"][0]["score"] = 3
    data["answers"].reverse()
    answers = validate_response(json.dumps(data), questionnaire)
    assert [answer.item_id for answer in answers] == [item.item_id for item in questionnaire.items]
    assert answers[0].status == "answered"
    assert answers[0].score == 3
