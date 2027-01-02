import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pyarrow as pa
import pytest
from pydantic import ValidationError

from src.clients.llm.exceptions import (
    LLMKeyRejectedError,
    LLMNoCreditError,
    LLMQuotaUsedUpError,
    LLMRequestError,
    LLMTimeoutError,
    LLMUnavailableError,
    PostsRefusedError,
    PromptTooLongError,
)
from src.clients.llm.registry import get_provider
from src.clients.llm.types import LLMReply
from src.questionnaires import processor
from src.questionnaires.constants import RESULT_SCHEMA
from src.questionnaires.exceptions import QuestionnaireNotFoundError
from src.questionnaires.processor import (
    MAX_FAILED_REPLIES,
    MAX_TIMED_OUT_IN_A_ROW,
    RETRY_DELAYS,
    build_processor,
    parse_reply,
)
from src.questionnaires.schemas import QuestionnaireRunParams, TextSize
from src.questionnaires.service import load_questionnaire
from src.questionnaires.types import Questionnaire
from src.shared.pipeline import Processor
from src.shared.types import Batch
from tests.questionnaires.helpers import ITEM_IDS, LLM, PARAMS, FakeProvider, reply, sent_posts

MAX_POSTS_BYTES = PARAMS.max_posts_bytes


def processor_for(params: QuestionnaireRunParams) -> Processor:
    questionnaire = load_questionnaire(params.questionnaire_id)
    return build_processor(params, questionnaire, LLM, {"temperature": 0}, lambda: None)


def author_batch(**texts_by_author: list[str]) -> Batch:
    rows = [
        {
            "author_seq": seq,
            "author_id": author_id,
            "post_id": f"{author_id}-{number}",
            "text": text,
        }
        for seq, (author_id, texts) in enumerate(texts_by_author.items())
        for number, text in enumerate(texts, start=1)
    ]
    return Batch(index=7, table=pa.Table.from_pylist(rows))


def test_every_author_gets_one_call_and_one_row_per_item(provider: FakeProvider) -> None:
    provider.respond = lambda: reply(O01=3, N02=None)

    result = processor_for(PARAMS)(author_batch(a1=["hello"], a2=["first", "second"]))

    assert result.index == 7
    assert result.table.schema.equals(RESULT_SCHEMA)
    rows = result.table.to_pylist()
    assert [(row["author_id"], row["item_id"]) for row in rows] == [
        (author_id, item_id) for author_id in ("a1", "a2") for item_id in ITEM_IDS
    ]
    assert rows[0] == {
        "author_id": "a1",
        "item_id": "O01",
        "status": "answered",
        "score": 3,
        "post_ids": ["a1-1"],
        "provider": "fake",
        "model_reported": "test-model-0125",
    }
    assert (rows[9]["status"], rows[9]["score"]) == ("insufficient_evidence", None)
    assert [sent_posts(call) for call in provider.calls] == [
        ["hello"],
        ["second", "first"],
    ]


def test_the_request_is_the_prompt_without_author_details_or_scoring_key(
    provider: FakeProvider,
) -> None:
    processor_for(PARAMS)(author_batch(author_77=["it costs $5"]))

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

    rows = processor_for(params)(author_batch(a1=texts)).table.to_pylist()

    assert sent_posts(provider.calls[0]) == ["newest", "I swam in the ocean"]
    assert [row["post_ids"] for row in rows] == [["a1-3", "a1-2"]] * len(ITEM_IDS)


@pytest.mark.parametrize(
    "post",
    [
        "My results: Extroversion 80%",
        "my Big 5 results are in",
        "my extraversion percentile is 90",
        "Neuroticism was 12",
        "took the NEO-PI-R today",
    ],
)
def test_a_post_with_the_authors_own_result_is_not_sent(provider: FakeProvider, post: str) -> None:
    processor_for(PARAMS)(author_batch(a1=["hello", post]))

    assert sent_posts(provider.calls[0]) == ["hello"]


@pytest.mark.parametrize("post", ["soldering a NeoPixel ring", "openness is what we need"])
def test_a_post_that_only_resembles_a_result_is_sent(provider: FakeProvider, post: str) -> None:
    processor_for(PARAMS)(author_batch(a1=[post]))

    assert sent_posts(provider.calls[0]) == [post]


def test_an_author_with_no_usable_posts_is_recorded_without_a_call(provider: FakeProvider) -> None:
    rows = processor_for(PARAMS)(author_batch(a1=["I am an ENFP"])).table.to_pylist()

    assert provider.calls == []
    assert len(rows) == len(ITEM_IDS)
    assert {(row["status"], row["score"]) for row in rows} == {("not_enough_data", None)}
    assert [row["post_ids"] for row in rows] == [[]] * len(ITEM_IDS)


def with_min_words(min_words: int) -> QuestionnaireRunParams:
    return PARAMS.model_copy(update={"min_words": min_words})


def test_one_word_is_enough_when_the_run_asks_for_one(provider: FakeProvider) -> None:
    rows = processor_for(with_min_words(1))(author_batch(a1=["Hello"])).table.to_pylist()

    assert sent_posts(provider.calls[0]) == ["Hello"]
    assert {row["status"] for row in rows} == {"answered"}


def test_an_author_with_fewer_words_than_the_run_asks_for_is_recorded_without_a_call(
    provider: FakeProvider,
) -> None:
    half = " ".join(["word"] * 50)
    # The excluded post has enough words, but it is not sent.
    short = [half, half.removesuffix(" word"), "My MBTI is INTJ " + half]

    rows = processor_for(with_min_words(100))(
        author_batch(a1=short, a2=[half, half])
    ).table.to_pylist()

    assert len(provider.calls) == 1
    assert {row["status"] for row in rows if row["author_id"] == "a1"} == {"not_enough_data"}
    assert {row["status"] for row in rows if row["author_id"] == "a2"} == {"answered"}


def test_links_and_mentions_do_not_count_as_text(provider: FakeProvider) -> None:
    posts = ["@user_a @user_b @user_c @user_d https://t.co/abc"] * 20

    rows = processor_for(PARAMS)(author_batch(a1=posts)).table.to_pylist()

    assert provider.calls == []
    assert {row["status"] for row in rows} == {"not_enough_data"}


def test_the_newest_posts_are_sent_until_one_is_cut(provider: FakeProvider) -> None:
    # Two bytes per character, so two of these fit and a third does not.
    long = "א" * (MAX_POSTS_BYTES // 5)

    processor_for(PARAMS)(author_batch(a1=["old", long, long, long, "newest"]))

    newest, *others, cut = sent_posts(provider.calls[0])
    assert [newest, *others] == ["newest", long, long]
    assert cut == "א" * ((MAX_POSTS_BYTES - len("newest") - 2 * len(long.encode())) // 2)


def test_a_run_with_long_text_sends_four_times_as_much(provider: FakeProvider) -> None:
    long = PARAMS.model_copy(update={"text_per_author": TextSize.LONG})

    processor_for(long)(author_batch(a1=["x" * 100_000]))

    assert sent_posts(provider.calls[0]) == ["x" * 48_000]


def test_a_post_with_no_room_left_is_not_sent(provider: FakeProvider) -> None:
    full = "x" * MAX_POSTS_BYTES

    rows = processor_for(PARAMS)(author_batch(a1=["old", full])).table.to_pylist()

    assert sent_posts(provider.calls[0]) == [full]
    assert rows[0]["post_ids"] == ["a1-2"]


def test_a_long_post_before_a_short_one_still_gives_enough_text(provider: FakeProvider) -> None:
    rows = processor_for(with_min_words(100))(
        author_batch(a1=["word " * MAX_POSTS_BYTES, "ok thanks"])
    ).table.to_pylist()

    assert {row["status"] for row in rows} == {"answered"}


def test_a_newest_post_that_does_not_fit_is_cut(provider: FakeProvider) -> None:
    # The first character shifts the rest, so the limit falls inside a character.
    processor_for(PARAMS)(author_batch(a1=["old", "x" + "א" * MAX_POSTS_BYTES]))

    assert sent_posts(provider.calls[0]) == ["x" + "א" * (MAX_POSTS_BYTES // 2 - 1)]


def test_an_invalid_reply_is_retried_when_the_next_one_can_differ(
    provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "options", {"temperature": 0.7})
    replies = iter(["not JSON", reply()])
    provider.respond = lambda: next(replies)

    rows = processor_for(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert len(provider.calls) == 2
    assert {row["status"] for row in rows} == {"answered"}


def test_an_author_whose_replies_stay_invalid_does_not_stop_the_batch(
    provider: FakeProvider,
) -> None:
    # At temperature 0 a second request would get the same reply, so there is only one.
    replies = iter(["not JSON", reply()])
    provider.respond = lambda: next(replies)

    rows = processor_for(PARAMS)(author_batch(a1=["hello"], a2=["hi"])).table.to_pylist()

    assert {row["status"] for row in rows if row["author_id"] == "a1"} == {"invalid_response"}
    assert {row["status"] for row in rows if row["author_id"] == "a2"} == {"answered"}


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The seconds the processor waited between attempts, without waiting."""
    waits: list[float] = []
    monkeypatch.setattr(processor.time, "sleep", waits.append)
    return waits


def answer_in_turn(*answers: str | Exception) -> Callable[[], str]:
    """Return or raise one answer per call."""
    remaining = iter(answers)

    def respond() -> str:
        answer = next(remaining)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return respond


def test_a_short_outage_does_not_stop_the_run(provider: FakeProvider, waits: list[float]) -> None:
    down = LLMUnavailableError("down")
    provider.respond = answer_in_turn(down, down, reply())

    rows = processor_for(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert waits == [10, 30]
    assert {row["status"] for row in rows} == {"answered"}


def test_an_outage_that_outlasts_the_attempts_stops_the_run(
    provider: FakeProvider, waits: list[float]
) -> None:
    provider.respond = answer_in_turn(*[LLMUnavailableError("down")] * (len(RETRY_DELAYS) + 1))

    with pytest.raises(LLMUnavailableError):
        processor_for(PARAMS)(author_batch(a1=["hello"]))

    assert len(provider.calls) == len(RETRY_DELAYS) + 1


def test_an_author_the_model_is_too_slow_for_does_not_stop_the_batch(
    provider: FakeProvider, waits: list[float]
) -> None:
    provider.respond = answer_in_turn(*[LLMTimeoutError("slow")] * MAX_FAILED_REPLIES, reply())

    rows = processor_for(PARAMS)(author_batch(a1=["hello"], a2=["hi"])).table.to_pylist()

    assert {row["status"] for row in rows if row["author_id"] == "a1"} == {"timed_out"}
    assert {row["status"] for row in rows if row["author_id"] == "a2"} == {"answered"}
    assert waits == []


def test_outages_do_not_use_up_the_second_try_after_a_late_reply(
    provider: FakeProvider, waits: list[float]
) -> None:
    down = LLMUnavailableError("down")
    provider.respond = answer_in_turn(down, LLMTimeoutError("slow"), down, reply())

    rows = processor_for(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert {row["status"] for row in rows} == {"answered"}
    assert waits == list(RETRY_DELAYS)


def test_authors_who_time_out_one_after_another_stop_the_run(provider: FakeProvider) -> None:
    slow = [LLMTimeoutError("slow")] * MAX_FAILED_REPLIES
    before_last = slow * (MAX_TIMED_OUT_IN_A_ROW - 1)
    # The answer in the middle starts the count again.
    provider.respond = answer_in_turn(*before_last, reply(), *before_last, *slow)
    process = processor_for(PARAMS)

    for _ in range(2 * MAX_TIMED_OUT_IN_A_ROW - 1):
        process(author_batch(a1=["hello"]))
    with pytest.raises(LLMTimeoutError):
        process(author_batch(a1=["hello"]))


def test_authors_still_in_flight_when_the_provider_is_stuck_are_not_saved_as_timed_out(
    provider: FakeProvider,
) -> None:
    slow = [LLMTimeoutError("slow")] * MAX_FAILED_REPLIES
    # The reply comes from an author sent before the run had to stop.
    provider.respond = answer_in_turn(*slow * MAX_TIMED_OUT_IN_A_ROW, *slow, reply(), *slow)
    process = processor_for(PARAMS)
    for _ in range(MAX_TIMED_OUT_IN_A_ROW - 1):
        process(author_batch(a1=["hello"]))

    with pytest.raises(LLMTimeoutError):
        process(author_batch(a1=["hello"]))
    with pytest.raises(LLMTimeoutError):
        process(author_batch(a1=["hello"]))
    rows = process(author_batch(a1=["hello"])).table.to_pylist()
    assert {row["status"] for row in rows} == {"answered"}
    with pytest.raises(LLMTimeoutError):
        process(author_batch(a1=["hello"]))


def test_slow_authors_do_not_stop_the_run_while_others_get_replies(provider: FakeProvider) -> None:
    all_sent = threading.Barrier(MAX_TIMED_OUT_IN_A_ROW + 1)
    other_author_got_a_reply = threading.Event()
    author = threading.local()

    def respond() -> str:
        if not author.is_sent:
            author.is_sent = True
            all_sent.wait(timeout=10)
        if author.is_slow:
            assert other_author_got_a_reply.wait(timeout=10)
            raise LLMTimeoutError("slow")
        return reply()

    provider.respond = respond
    process = processor_for(PARAMS)

    def status(is_slow: bool) -> str:
        author.is_sent, author.is_slow = False, is_slow
        rows = process(author_batch(a1=["hello"])).table.to_pylist()
        if not is_slow:
            other_author_got_a_reply.set()
        return rows[0]["status"]

    with ThreadPoolExecutor(MAX_TIMED_OUT_IN_A_ROW + 1) as threads:
        statuses = list(threads.map(status, [False] + [True] * MAX_TIMED_OUT_IN_A_ROW))

    assert statuses == ["answered"] + ["timed_out"] * MAX_TIMED_OUT_IN_A_ROW


def test_an_authors_own_invalid_reply_does_not_hide_that_it_then_timed_out(
    provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "options", {"temperature": 0.7})
    slow = LLMTimeoutError("slow")
    others = [slow] * MAX_FAILED_REPLIES * (MAX_TIMED_OUT_IN_A_ROW - 1)
    provider.respond = answer_in_turn("not JSON", slow, *others)
    process = processor_for(PARAMS)

    for _ in range(MAX_TIMED_OUT_IN_A_ROW - 1):
        process(author_batch(a1=["hello"]))
    with pytest.raises(LLMTimeoutError):
        process(author_batch(a1=["hello"]))


def test_only_the_first_of_many_authors_who_time_out_together_are_saved(
    provider: FakeProvider,
) -> None:
    all_sent = threading.Barrier(8)

    def respond() -> str:
        all_sent.wait(timeout=10)
        raise LLMTimeoutError("slow")

    provider.respond = respond
    process = processor_for(PARAMS)

    def is_saved(_: int) -> bool:
        try:
            process(author_batch(a1=["hello"]))
        except LLMTimeoutError:
            return False
        return True

    with ThreadPoolExecutor(8) as threads:
        saved = list(threads.map(is_saved, range(8)))

    assert saved.count(True) == MAX_TIMED_OUT_IN_A_ROW - 1


@pytest.mark.parametrize(
    "error",
    [
        LLMRequestError("not installed"),
        LLMQuotaUsedUpError("Fake", datetime(2027, 1, 1, tzinfo=UTC)),
        LLMNoCreditError("Fake"),
        LLMKeyRejectedError("Fake"),
    ],
)
def test_a_refused_request_stops_the_run_at_once(
    provider: FakeProvider, waits: list[float], error: LLMRequestError
) -> None:
    provider.respond = answer_in_turn(error)

    with pytest.raises(type(error)):
        processor_for(PARAMS)(author_batch(a1=["hello"]))

    assert (len(provider.calls), waits) == (1, [])


def test_every_row_says_which_provider_and_model_answered(provider: FakeProvider) -> None:
    slow = [LLMTimeoutError("slow")] * MAX_FAILED_REPLIES
    provider.respond = answer_in_turn(reply(), "not JSON", *slow)
    posts = ["hello there"]

    rows = processor_for(with_min_words(2))(
        author_batch(answered=posts, invalid=posts, slow=posts, short=["hi"])
    ).table.to_pylist()

    sources = {row["author_id"]: (row["provider"], row["model_reported"]) for row in rows}
    assert sources == {
        "answered": ("fake", "test-model-0125"),
        "invalid": ("fake", "test-model-0125"),
        "slow": ("fake", None),
        "short": (None, None),
    }


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (PromptTooLongError("too long"), "posts_too_long"),
        (PostsRefusedError("refused"), "posts_refused"),
    ],
)
def test_an_author_whose_posts_are_not_taken_does_not_stop_the_batch(
    provider: FakeProvider, error: LLMRequestError, status: str
) -> None:
    provider.respond = answer_in_turn(error, reply())

    rows = processor_for(PARAMS)(author_batch(a1=["hello"], a2=["hi"])).table.to_pylist()

    assert {row["status"] for row in rows if row["author_id"] == "a1"} == {status}
    assert {row["status"] for row in rows if row["author_id"] == "a2"} == {"answered"}


@pytest.mark.parametrize("answer", [True, 4, "4", None, "Agree strongly", ""])
def test_a_reply_with_an_answer_outside_the_scale_is_invalid(
    provider: FakeProvider, answer: object
) -> None:
    provider.respond = lambda: json.dumps({**json.loads(reply()), "1": answer})

    rows = processor_for(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert {row["status"] for row in rows} == {"invalid_response"}


@pytest.mark.parametrize("numbers", [range(1, 10), range(1, 12), range(0, 10)])
def test_a_reply_that_does_not_match_the_items_is_invalid(
    provider: FakeProvider, numbers: range
) -> None:
    provider.respond = lambda: json.dumps({str(number): "NA" for number in numbers})

    rows = processor_for(PARAMS)(author_batch(a1=["hello"])).table.to_pylist()

    assert {row["status"] for row in rows} == {"invalid_response"}


def test_a_scale_that_starts_at_zero_is_supported() -> None:
    questionnaire = Questionnaire.model_validate(
        {
            **load_questionnaire("big_five_demo").model_dump(),
            "scale": {0: "Not at all", 3: "Nearly every day"},
        }
    )
    answers = json.dumps({str(number): "Not at all" for number in range(1, 11)})

    rows = parse_reply(LLMReply(answers, None), "a1", questionnaire, ["p1"], "fake")

    assert {(row["status"], row["score"]) for row in rows} == {("answered", 0)}


@pytest.mark.parametrize("scale", [{1: "Yes", 2: "Yes"}, {1: "Yes", 2: "NA"}])
def test_scale_labels_that_do_not_identify_a_score_are_rejected(scale: dict[int, str]) -> None:
    data = {**load_questionnaire("big_five_demo").model_dump(), "scale": scale}

    with pytest.raises(ValidationError, match="scale labels"):
        Questionnaire.model_validate(data)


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


def test_more_posts_than_fit_in_a_request_are_refused() -> None:
    with pytest.raises(ValidationError, match="posts_per_author"):
        QuestionnaireRunParams.model_validate({**PARAMS.model_dump(), "posts_per_author": 81})


def test_an_unknown_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_provider("missing")
