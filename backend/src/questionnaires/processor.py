import logging
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from itertools import islice
from pathlib import Path
from string import Template
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
from pydantic import JsonValue, SecretStr, TypeAdapter, ValidationError

from src.clients.llm.exceptions import (
    LLMTimeoutError,
    LLMUnavailableError,
    PostsRefusedError,
    PromptTooLongError,
)
from src.clients.llm.registry import get_provider
from src.clients.llm.types import LLMReply
from src.jobs.types import LLMChoice
from src.questionnaires.constants import (
    NO_ANSWER,
    PROMPT_VERSION,
    RESULT_SCHEMA,
    AnswerStatus,
)
from src.questionnaires.exceptions import InvalidResponseError
from src.questionnaires.schemas import QuestionnaireRunParams
from src.questionnaires.types import Post, Questionnaire
from src.shared.pipeline import Processor
from src.shared.text import count_words
from src.shared.types import Batch, BatchResult

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).parent / "prompts"
# Seconds to wait after each failed attempt but the last, so a run survives a short outage.
RETRY_DELAYS = (10, 30)
# Late or invalid replies before an author is skipped. One more try is enough for a first
# request that was late because it also loaded the model.
MAX_FAILED_REPLIES = 2
# One slow author is skipped; this many in a row, with no reply to any other author while they
# waited, mean the provider itself is stuck, and going on would leave the rest of the run without
# scores.
MAX_TIMED_OUT_IN_A_ROW = 3
# Item number -> scale label or NO_ANSWER.
REPLY = TypeAdapter(dict[str, str])


def build_processor(
    params: QuestionnaireRunParams,
    questionnaire: Questionnaire,
    llm: LLMChoice,
    options: Mapping[str, JsonValue],
    read_api_key: Callable[[], SecretStr | None],
) -> Processor:
    """Return a processor that answers the questionnaire for every author in a batch.

    Several threads may call it at once. An author without an answer in time then counts toward
    ``MAX_TIMED_OUT_IN_A_ROW`` only if no other author got a reply since its first request.

    It makes one LLM call per author, repeated if the reply is late, the provider is
    unavailable, or the reply is invalid and another one could differ. Any other provider
    error, an outage that outlasts ``RETRY_DELAYS``, or ``MAX_TIMED_OUT_IN_A_ROW`` authors
    without an answer in time propagates and stops the run, which can then be resumed.

    Args:
        llm: What to ask; a resume may have chosen another provider than params.
        options: What each request sends besides the prompt, as the run stores them.
        read_api_key: Returns the user's own key, or None for a provider without one. Called
            again before each author, so a key its user removed is not used for another one.
    """
    provider = get_provider(llm.provider)
    system = build_system_prompt(questionnaire)
    timed_out_in_a_row = 0
    replies = 0
    count_lock = threading.Lock()

    def count_reply() -> None:
        nonlocal timed_out_in_a_row, replies
        with count_lock:
            replies += 1
            # Once the run has to stop, a late reply must not let the authors still in flight be
            # saved as timed out: a resume would never ask them again.
            if timed_out_in_a_row < MAX_TIMED_OUT_IN_A_ROW:
                timed_out_in_a_row = 0

    def count_timed_out_author(replies_before: int) -> bool:
        """Return whether the provider is stuck, so the run has to stop.

        Args:
            replies_before: The replies up to the author's first request, and its own since.
        """
        nonlocal timed_out_in_a_row
        with count_lock:
            if replies == replies_before:
                timed_out_in_a_row += 1
            return timed_out_in_a_row >= MAX_TIMED_OUT_IN_A_ROW

    def answer_author(author_id: str, author_posts: list[Post]) -> list[dict[str, Any]]:
        posts = select_posts(
            author_posts, questionnaire, params.posts_per_author, params.max_posts_bytes
        )
        if sum(count_words(post.text) for post in posts) < params.required_words:
            return unscored_rows(author_id, questionnaire, AnswerStatus.NOT_ENOUGH_DATA, [])
        user = build_user_prompt(posts, questionnaire)
        post_ids = [post.post_id for post in posts]
        api_key = read_api_key()
        outages = 0
        failed_replies = 0
        model_reported = None
        replies_before = replies
        while failed_replies < MAX_FAILED_REPLIES:
            try:
                reply = provider.complete(
                    model=llm.model, system=system, user=user, options=options, api_key=api_key
                )
                count_reply()
                replies_before += 1
                model_reported = reply.model_reported
                return parse_reply(reply, author_id, questionnaire, post_ids, llm.provider)
            except PromptTooLongError:
                # Posts of mostly emoji can be within the bytes and still not fit.
                logger.warning("An author's posts are too long for model %s", llm.model)
                return unscored_rows(
                    author_id,
                    questionnaire,
                    AnswerStatus.POSTS_TOO_LONG,
                    post_ids,
                    llm.provider,
                )
            except PostsRefusedError:
                # One author's posts, e.g. about self-harm; a resume would meet them again.
                logger.warning("The provider of model %s refused an author's posts", llm.model)
                return unscored_rows(
                    author_id,
                    questionnaire,
                    AnswerStatus.POSTS_REFUSED,
                    post_ids,
                    llm.provider,
                )
            except LLMTimeoutError:
                logger.warning("Model %s did not answer in time", llm.model)
                failed_replies += 1
                if failed_replies == MAX_FAILED_REPLIES:
                    if count_timed_out_author(replies_before):
                        raise
                    return unscored_rows(
                        author_id,
                        questionnaire,
                        AnswerStatus.TIMED_OUT,
                        post_ids,
                        llm.provider,
                    )
            except LLMUnavailableError:
                if outages == len(RETRY_DELAYS):
                    raise
                logger.warning("The provider of model %s is unavailable", llm.model)
                time.sleep(RETRY_DELAYS[outages])
                outages += 1
            except InvalidResponseError:
                # Not the reply itself: it may quote the author's posts.
                logger.warning("Invalid questionnaire reply from model %s", llm.model)
                if provider.repeats_replies:
                    break
                failed_replies += 1
        return unscored_rows(
            author_id,
            questionnaire,
            AnswerStatus.INVALID_RESPONSE,
            post_ids,
            llm.provider,
            model_reported,
        )

    def process(batch: Batch) -> BatchResult:
        rows = [
            row
            for author_id, author_posts in iter_authors(batch.table)
            for row in answer_author(author_id, author_posts)
        ]
        return BatchResult(
            index=batch.index, table=pa.Table.from_pylist(rows, schema=RESULT_SCHEMA)
        )

    return process


def iter_authors(table: pa.Table) -> Iterator[tuple[str, list[Post]]]:
    """Yield each author's id and posts, oldest first, from an AUTHOR batch."""
    runs = pc.run_end_encode(table["author_seq"].combine_chunks())
    start = 0
    for end in runs.run_ends.to_pylist():
        posts = table.slice(start, end - start)
        yield (
            posts["author_id"][0].as_py(),
            list(map(Post, posts["post_id"].to_pylist(), posts["text"].to_pylist())),
        )
        start = end


def select_posts(
    posts: list[Post], questionnaire: Questionnaire, limit: int, max_bytes: int
) -> list[Post]:
    """Return the latest posts that do not reveal the answer, newest first.

    The first post that does not fit in ``max_bytes`` is cut to fit, and is the last.
    """
    pattern = questionnaire.exclude_posts_matching
    usable = (post for post in reversed(posts) if pattern is None or not pattern.search(post.text))
    selected: list[Post] = []
    free_bytes = max_bytes
    for post in islice(usable, limit):
        encoded = post.text.encode()
        if len(encoded) > free_bytes:
            # errors="ignore" drops a character the cut splits.
            cut = encoded[:free_bytes].decode(errors="ignore")
            return [*selected, post._replace(text=cut)] if cut else selected
        selected.append(post)
        free_bytes -= len(encoded)
    return selected


def read_prompt(part: str) -> Template:
    path = PROMPTS_DIR / f"{PROMPT_VERSION}_{part}.txt"
    return Template(path.read_text(encoding="utf-8"))


def build_system_prompt(questionnaire: Questionnaire) -> str:
    """Return the instructions, with the answers the questionnaire allows."""
    answers = [*questionnaire.scale.values(), NO_ANSWER]
    return read_prompt("system").substitute(answers="\n".join(f"- {answer}" for answer in answers))


def build_user_prompt(posts: list[Post], questionnaire: Questionnaire) -> str:
    """Return the posts and numbered items: no author details and no scoring key."""
    items = [f"{number}. {item.text}" for number, item in enumerate(questionnaire.items, start=1)]
    return read_prompt("user").substitute(
        posts="\n".join(post.text for post in posts), items="\n".join(items)
    )


def parse_reply(
    reply: LLMReply,
    author_id: str,
    questionnaire: Questionnaire,
    post_ids: list[str],
    provider: str,
) -> list[dict[str, Any]]:
    """Return one result row per item, in the questionnaire's order.

    Raises:
        InvalidResponseError: the reply is not the requested JSON, does not answer exactly
            the questionnaire's items, or has an answer outside the scale.
    """
    try:
        answers = REPLY.validate_json(reply.text)
    except ValidationError as exc:
        raise InvalidResponseError("the reply is not the requested JSON") from exc
    numbered_items = {str(number): item for number, item in enumerate(questionnaire.items, start=1)}
    if answers.keys() != numbered_items.keys():
        raise InvalidResponseError("the reply must answer every item")
    scores = {label: score for score, label in questionnaire.scale.items()}
    if not set(answers.values()) <= {*scores, NO_ANSWER}:
        raise InvalidResponseError("the reply has an answer outside the scale")
    return [
        {
            "author_id": author_id,
            "item_id": item.item_id,
            "status": (
                AnswerStatus.INSUFFICIENT_EVIDENCE
                if answers[number] == NO_ANSWER
                else AnswerStatus.ANSWERED
            ).value,
            "score": scores.get(answers[number]),
            "post_ids": post_ids,
            "provider": provider,
            "model_reported": reply.model_reported,
        }
        for number, item in numbered_items.items()
    ]


def unscored_rows(
    author_id: str,
    questionnaire: Questionnaire,
    status: AnswerStatus,
    post_ids: list[str],
    provider: str | None = None,
    model_reported: str | None = None,
) -> list[dict[str, Any]]:
    """Return one row without a score per item, so the author is still in the results."""
    return [
        {
            "author_id": author_id,
            "item_id": item.item_id,
            "status": status.value,
            "score": None,
            "post_ids": post_ids,
            "provider": provider,
            "model_reported": model_reported,
        }
        for item in questionnaire.items
    ]
