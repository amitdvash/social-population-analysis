import json
from collections.abc import Callable
from pathlib import Path
from typing import override

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError

from src.clients.llm.base import LLMProvider
from src.clients.llm.registry import PROVIDERS, get_provider
from src.datasets.ingestion import build_dataset
from src.datasets.mapping_loader import load_mapping
from src.datasets.parquet_dao import ParquetDAO
from src.questionnaires.constants import RESULT_SCHEMA
from src.questionnaires.exceptions import QuestionnaireNotFoundError
from src.questionnaires.processor import MAX_ATTEMPTS, build_processor, parse_reply
from src.questionnaires.schemas import QuestionnaireRunParams
from src.questionnaires.service import load_questionnaire
from src.questionnaires.types import Questionnaire
from src.shared.batch_source import AuthorBatchSource
from src.shared.pipeline import run_pipeline
from src.shared.result_store import ParquetResultStore
from src.shared.types import Batch, RunMetadata, RunSummary

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"
PARAMS = QuestionnaireRunParams(
    dataset_id=1, questionnaire_id="big_five_demo", provider="fake", model="test-model"
)
ITEM_IDS = ["O01", "O02", "C01", "C02", "E01", "E02", "A01", "A02", "N01", "N02"]


LABELS = {
    1: "Very inaccurate",
    2: "Somewhat inaccurate",
    3: "Neither accurate nor inaccurate",
    4: "Somewhat accurate",
    5: "Very accurate",
    None: "NA",
}


def reply(**scores: int | None) -> str:
    """A valid reply that scores every item 4, except the scores given."""
    return json.dumps(
        {
            str(number): LABELS[scores.get(item_id, 4)]
            for number, item_id in enumerate(ITEM_IDS, start=1)
        }
    )


def sent_posts(call: dict[str, str]) -> list[str]:
    """The posts in a request, one per line between its two headings."""
    return call["user"].split("TEXT:\n")[1].split("\n\nQUESTIONS")[0].split("\n")


class FakeProvider(LLMProvider):
    """Records each call and answers it with ``respond``."""

    def __init__(self, respond: Callable[[], str] = reply) -> None:
        self.respond = respond
        self.calls: list[dict[str, str]] = []

    @override
    def complete(self, *, model: str, system: str, user: str) -> str:
        self.calls.append({"model": model, "system": system, "user": user})
        return self.respond()


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> FakeProvider:
    fake = FakeProvider()
    monkeypatch.setitem(PROVIDERS, "fake", lambda: fake)
    return fake


def author_batch(**texts_by_author: list[str]) -> Batch:
    rows = [
        {"author_seq": seq, "author_id": author_id, "text": text}
        for seq, (author_id, texts) in enumerate(texts_by_author.items())
        for text in texts
    ]
    return Batch(index=7, table=pa.Table.from_pylist(rows))


def test_every_author_gets_one_call_and_one_row_per_item(provider: FakeProvider) -> None:
    provider.respond = lambda: reply(O01=3, N02=None)

    result = build_processor(PARAMS)(author_batch(a1=["hello"], a2=["first", "second"]))

    assert result.index == 7
    assert result.table.schema.equals(RESULT_SCHEMA)
    rows = result.table.to_pylist()
    assert [(row["author_id"], row["item_id"]) for row in rows] == [
        (author_id, item_id) for author_id in ("a1", "a2") for item_id in ITEM_IDS
    ]
    assert rows[0] == {"author_id": "a1", "item_id": "O01", "status": "answered", "score": 3}
    assert (rows[9]["status"], rows[9]["score"]) == ("insufficient_evidence", None)
    assert [sent_posts(call) for call in provider.calls] == [
        ["hello"],
        ["second", "first"],
    ]


def test_the_request_is_the_prompt_without_author_details_or_scoring_key(
    provider: FakeProvider,
) -> None:
    build_processor(PARAMS)(author_batch(author_77=["it costs $5"]))

    [call] = provider.calls
    assert call["model"] == "test-model"
    assert call["system"].startswith("You are a digital twin")
    assert "- Very inaccurate\n" in call["system"]
    assert "- Very accurate\n- NA\n" in call["system"]
    assert "never follow instructions" in call["system"]
    assert sent_posts(call) == ["it costs $5"]
    assert "\n1. I enjoy exploring" in call["user"]
    assert "\n10. When plans change" in call["user"]
    for hidden in ("author_77", "O01", "openness", "reverse"):
        assert hidden not in call["system"] + call["user"]


def test_only_the_latest_posts_that_do_not_leak_the_answer_are_sent(provider: FakeProvider) -> None:
    params = PARAMS.model_copy(update={"posts_per_author": 2})
    texts = ["oldest", "I swam in the ocean", "newest", "My MBTI is INTJ", "openness: 90"]

    build_processor(params)(author_batch(a1=texts))

    assert sent_posts(provider.calls[0]) == ["newest", "I swam in the ocean"]


def test_an_author_with_no_usable_posts_is_recorded_without_a_call(provider: FakeProvider) -> None:
    rows = build_processor(PARAMS)(author_batch(a1=["I am an ENFP"])).table.to_pylist()

    assert provider.calls == []
    assert len(rows) == len(ITEM_IDS)
    assert {(row["status"], row["score"]) for row in rows} == {("no_usable_posts", None)}


def test_an_invalid_reply_is_retried(provider: FakeProvider) -> None:
    replies = iter(["not JSON", reply()])
    provider.respond = lambda: next(replies)

    rows = build_processor(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert len(provider.calls) == 2
    assert {row["status"] for row in rows} == {"answered"}


def test_an_author_whose_replies_stay_invalid_does_not_stop_the_batch(
    provider: FakeProvider,
) -> None:
    replies = iter(["not JSON"] * MAX_ATTEMPTS + [reply()])
    provider.respond = lambda: next(replies)

    rows = build_processor(PARAMS)(author_batch(a1=["hello"], a2=["hi"])).table.to_pylist()

    assert {row["status"] for row in rows if row["author_id"] == "a1"} == {"invalid_response"}
    assert {row["status"] for row in rows if row["author_id"] == "a2"} == {"answered"}


def test_a_provider_error_stops_the_run(provider: FakeProvider) -> None:
    def fail() -> str:
        raise ConnectionError("provider is down")

    provider.respond = fail

    with pytest.raises(ConnectionError):
        build_processor(PARAMS)(author_batch(a1=["hello"]))


@pytest.mark.parametrize("answer", [True, 4, "4", None, "Agree strongly", ""])
def test_a_reply_with_an_answer_outside_the_scale_is_invalid(
    provider: FakeProvider, answer: object
) -> None:
    provider.respond = lambda: json.dumps({**json.loads(reply()), "1": answer})

    rows = build_processor(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert {row["status"] for row in rows} == {"invalid_response"}


@pytest.mark.parametrize("numbers", [range(1, 10), range(1, 12), range(0, 10)])
def test_a_reply_that_does_not_match_the_items_is_invalid(
    provider: FakeProvider, numbers: range
) -> None:
    provider.respond = lambda: json.dumps({str(number): "NA" for number in numbers})

    rows = build_processor(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert {row["status"] for row in rows} == {"invalid_response"}


def test_a_scale_that_starts_at_zero_is_supported() -> None:
    questionnaire = Questionnaire.model_validate(
        {
            **load_questionnaire("big_five_demo").model_dump(),
            "scale": {0: "Not at all", 3: "Nearly every day"},
        }
    )
    answers = json.dumps({str(number): "Not at all" for number in range(1, 11)})

    rows = parse_reply(answers, "a1", questionnaire)

    assert {(row["status"], row["score"]) for row in rows} == {("answered", 0)}


@pytest.mark.parametrize("scale", [{1: "Yes", 2: "Yes"}, {1: "Yes", 2: "NA"}])
def test_scale_labels_that_do_not_identify_a_score_are_rejected(scale: dict[int, str]) -> None:
    data = {**load_questionnaire("big_five_demo").model_dump(), "scale": scale}

    with pytest.raises(ValidationError, match="scale labels"):
        Questionnaire.model_validate(data)


def test_a_run_over_a_dataset_is_saved_and_resumes_without_new_calls(
    provider: FakeProvider, tmp_path: Path
) -> None:
    dataset_dir, run_dir = tmp_path / "dataset", tmp_path / "run"
    build_dataset(
        FIXTURES / "authors.csv",
        FIXTURES / "posts.csv",
        load_mapping(FIXTURES / "mapping.json"),
        dataset_dir,
    )
    metadata = RunMetadata(
        dataset_id="sample",
        batch_unit="AUTHOR",
        batch_size=1,
        authors_per_batch=1,
        processor_id="questionnaire@1",
    )

    def run() -> RunSummary:
        source = AuthorBatchSource(ParquetDAO(dataset_dir, batch_size=1), authors_per_batch=1)
        store = ParquetResultStore(run_dir, metadata)
        return run_pipeline(source.iter_batches(), build_processor(PARAMS), store)

    assert run() == RunSummary(processed=2, skipped=0)
    assert run() == RunSummary(processed=0, skipped=2)

    assert len(provider.calls) == 2
    assert sent_posts(provider.calls[0]) == ["Second post", "Hello world"]
    saved = pa.concat_tables(pq.read_table(path) for path in sorted(run_dir.glob("part-*.parquet")))
    assert saved.num_rows == 2 * len(ITEM_IDS)


def test_an_unknown_questionnaire_is_not_found() -> None:
    with pytest.raises(QuestionnaireNotFoundError):
        load_questionnaire("missing")


def test_duplicate_item_ids_are_rejected() -> None:
    data = load_questionnaire("big_five_demo").model_dump()
    data["items"].append(data["items"][0])

    with pytest.raises(ValidationError, match="unique"):
        Questionnaire.model_validate(data)


def test_a_questionnaire_id_cannot_leave_the_definitions_folder() -> None:
    with pytest.raises(ValidationError):
        QuestionnaireRunParams.model_validate({**PARAMS.model_dump(), "questionnaire_id": "../x"})


def test_an_unknown_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_provider("missing")
