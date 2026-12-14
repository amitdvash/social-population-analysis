import logging
import time
from collections.abc import Iterator
from itertools import islice
from pathlib import Path
from string import Template
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
from pydantic import TypeAdapter, ValidationError

from src.clients.llm.exceptions import LLMUnavailableError, PromptTooLongError
from src.clients.llm.registry import get_provider
from src.questionnaires.constants import (
    MAX_POSTS_BYTES,
    MIN_WORDS,
    NO_ANSWER,
    PROMPT_VERSION,
    RESULT_SCHEMA,
    AnswerStatus,
)
from src.questionnaires.exceptions import InvalidResponseError
from src.questionnaires.schemas import QuestionnaireRunParams
from src.questionnaires.service import load_questionnaire
from src.questionnaires.types import Questionnaire
from src.shared.pipeline import Processor
from src.shared.types import Batch, BatchResult

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).parent / "prompts"
MAX_ATTEMPTS = 3
# Seconds to wait after each failed attempt but the last, so a run survives a short outage.
RETRY_DELAYS = (10, 30)
# Item number -> scale label or NO_ANSWER.
REPLY = TypeAdapter(dict[str, str])


def build_processor(params: QuestionnaireRunParams) -> Processor:
    """Return a processor that answers the questionnaire for every author in a batch.

    It makes one LLM call per author, repeated if the reply is invalid or the provider is
    unavailable. Any other provider error, or an outage that outlasts the attempts,
    propagates and stops the run, which can then be resumed.
    """
    questionnaire = load_questionnaire(params.questionnaire_id)
    provider = get_provider(params.provider)
    system = build_system_prompt(questionnaire)

    def answer_author(author_id: str, texts: list[str]) -> list[dict[str, Any]]:
        posts = select_posts(texts, questionnaire, params.posts_per_author)
        if sum(len(post.split()) for post in posts) < MIN_WORDS:
            return unscored_rows(author_id, questionnaire, AnswerStatus.NOT_ENOUGH_DATA)
        user = build_user_prompt(posts, questionnaire)
        for attempt in range(MAX_ATTEMPTS):
            try:
                reply = provider.complete(model=params.model, system=system, user=user)
                return parse_reply(reply, author_id, questionnaire)
            except PromptTooLongError:
                # Posts of mostly emoji can pass MAX_POSTS_BYTES and still not fit.
                logger.warning("An author's posts are too long for model %s", params.model)
                break
            except LLMUnavailableError:
                if attempt == MAX_ATTEMPTS - 1:
                    raise
                logger.warning("The provider of model %s is unavailable", params.model)
                time.sleep(RETRY_DELAYS[attempt])
            except InvalidResponseError:
                # Not the reply itself: it may quote the author's posts.
                logger.warning("Invalid questionnaire reply from model %s", params.model)
        return unscored_rows(author_id, questionnaire, AnswerStatus.INVALID_RESPONSE)

    def process(batch: Batch) -> BatchResult:
        rows = [
            row
            for author_id, texts in iter_authors(batch.table)
            for row in answer_author(author_id, texts)
        ]
        return BatchResult(
            index=batch.index, table=pa.Table.from_pylist(rows, schema=RESULT_SCHEMA)
        )

    return process


def iter_authors(table: pa.Table) -> Iterator[tuple[str, list[str]]]:
    """Yield each author's id and texts, oldest first, from an AUTHOR batch."""
    runs = pc.run_end_encode(table["author_seq"].combine_chunks())
    start = 0
    for end in runs.run_ends.to_pylist():
        posts = table.slice(start, end - start)
        yield posts["author_id"][0].as_py(), posts["text"].to_pylist()
        start = end


def select_posts(texts: list[str], questionnaire: Questionnaire, limit: int) -> list[str]:
    """Return the latest posts that do not reveal the answer, newest first.

    Stops at the first post that does not fit in ``MAX_POSTS_BYTES``. If that is the newest
    one, it is cut to fit.
    """
    pattern = questionnaire.exclude_posts_matching
    usable = (text for text in reversed(texts) if pattern is None or not pattern.search(text))
    selected: list[str] = []
    free_bytes = MAX_POSTS_BYTES
    for text in islice(usable, limit):
        encoded = text.encode()
        if len(encoded) > free_bytes:
            # errors="ignore" drops a character the cut splits.
            return selected or [encoded[:free_bytes].decode(errors="ignore")]
        selected.append(text)
        free_bytes -= len(encoded)
    return selected


def read_prompt(part: str) -> Template:
    path = PROMPTS_DIR / f"{PROMPT_VERSION}_{part}.txt"
    return Template(path.read_text(encoding="utf-8"))


def build_system_prompt(questionnaire: Questionnaire) -> str:
    """Return the instructions, with the answers the questionnaire allows."""
    answers = [*questionnaire.scale.values(), NO_ANSWER]
    return read_prompt("system").substitute(answers="\n".join(f"- {answer}" for answer in answers))


def build_user_prompt(posts: list[str], questionnaire: Questionnaire) -> str:
    """Return the posts and numbered items: no author details and no scoring key."""
    items = [f"{number}. {item.text}" for number, item in enumerate(questionnaire.items, start=1)]
    return read_prompt("user").substitute(posts="\n".join(posts), items="\n".join(items))


def parse_reply(reply: str, author_id: str, questionnaire: Questionnaire) -> list[dict[str, Any]]:
    """Return one result row per item, in the questionnaire's order.

    Raises:
        InvalidResponseError: the reply is not the requested JSON, does not answer exactly
            the questionnaire's items, or has an answer outside the scale.
    """
    try:
        answers = REPLY.validate_json(reply)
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
        }
        for number, item in numbered_items.items()
    ]


def unscored_rows(
    author_id: str, questionnaire: Questionnaire, status: AnswerStatus
) -> list[dict[str, Any]]:
    """Return one row without a score per item, so the author is still in the results."""
    return [
        {"author_id": author_id, "item_id": item.item_id, "status": status.value, "score": None}
        for item in questionnaire.items
    ]
