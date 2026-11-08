import json
import re
from collections import defaultdict
from datetime import datetime
from heapq import nlargest
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from src.clients.llm import get_provider
from src.clients.llm.base import LLMProvider
from src.datasets.parquet_dao import ParquetDAO
from src.questionnaires.exceptions import NoUsablePostsError, QuestionnaireError
from src.questionnaires.types import (
    AuthorEstimate,
    ItemEstimate,
    ProviderResponse,
    Questionnaire,
    TraitEstimate,
)
from src.shared.types import TextRecord

_RESOURCE_DIR = Path(__file__).parent
PROMPT_VERSION = "author_v1"
# Exclude entire posts conservatively rather than risk leaking self-reported test results.
_TEST_RESULT_MARKERS = re.compile(
    r"\b(?:[IE][NS][TF][JP]|MBTI|big[ -]?five|OCEAN|IPIP|NEO[ -]?(?:PI|FFI)|"
    r"personality\s+(?:test|type|score|result)|"
    r"(?:openness|conscientiousness|extraversion|agreeableness|neuroticism)"
    r"\s*(?:score|[:=]|\d))\b|מבחן אישיות|טיפוס אישיות|תוצאות אישיות",
    re.IGNORECASE,
)


def load_questionnaire(path: Path | None = None) -> Questionnaire:
    """Load a separate versioned JSON definition; default to the development demo."""
    path = path or _RESOURCE_DIR / "definitions" / "big_five_demo.json"
    try:
        return Questionnaire.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise QuestionnaireError(f"Invalid questionnaire definition: {exc}") from exc


def select_author_posts(dao: ParquetDAO, author_id: str, post_limit: int = 5) -> list[TextRecord]:
    """Keep the latest eligible posts for one author using bounded batch memory."""
    if post_limit < 1:
        raise QuestionnaireError("post_limit must be positive")
    selected: list[tuple[datetime, str, str]] = []
    for _, table in dao.iter_post_batches():
        candidates = [
            (row["created_at"], row["post_id"], row["text"])
            for row in table.to_pylist()
            if row["author_id"] == author_id
            and row["text"]
            and row["text"].strip()
            and row["created_at"] is not None
            and not _TEST_RESULT_MARKERS.search(row["text"])
        ]
        selected = nlargest(post_limit, [*selected, *candidates])
    return [TextRecord(post_id=pid, author_id=author_id, text=text) for _, pid, text in selected]


def validate_response(raw: str, questionnaire: Questionnaire) -> list[ItemEstimate]:
    """Reject malformed JSON, mismatched item identifiers and invalid scores."""
    try:
        answers = ProviderResponse.model_validate_json(raw).answers
    except ValidationError as exc:
        raise QuestionnaireError(f"Invalid provider response: {exc}") from exc
    actual = [answer.item_id for answer in answers]
    expected = [item.item_id for item in questionnaire.items]
    if len(actual) != len(set(actual)) or set(actual) != set(expected):
        raise QuestionnaireError(
            "Provider response must contain each questionnaire item exactly once"
        )
    by_id = {answer.item_id: answer for answer in answers}
    return [by_id[item_id] for item_id in expected]


def summarize_traits(
    questionnaire: Questionnaire, answers: list[ItemEstimate]
) -> list[TraitEstimate]:
    """Average scored items only when every item of a trait was answered."""
    by_id = {answer.item_id: answer for answer in answers}
    values: dict[str, list[int]] = defaultdict(list)
    totals: dict[str, int] = defaultdict(int)
    for item in questionnaire.items:
        totals[item.trait] += 1
        score = by_id[item.item_id].score
        if score is not None:
            values[item.trait].append(score if item.direction == "direct" else 6 - score)
    return [
        TraitEstimate(
            trait=trait,
            model_estimated_score=(
                sum(values[trait]) / total if len(values[trait]) == total else None
            ),
            answered_items=len(values[trait]),
            total_items=total,
        )
        for trait, total in totals.items()
    ]


def estimate_author(
    dao: ParquetDAO,
    author_id: str,
    questionnaire: Questionnaire,
    *,
    post_limit: int = 5,
    provider: LLMProvider | None = None,
) -> AuthorEstimate:
    """Estimate all questionnaire responses for one author in one provider call."""
    posts = select_author_posts(dao, author_id, post_limit)
    if not posts:
        raise NoUsablePostsError(
            f"No usable posts for author {author_id!r}; provider was not called"
        )
    provider = provider if provider is not None else get_provider()
    payload = json.dumps(
        {
            "posts": [{"post_id": post.post_id, "text": post.text} for post in posts],
            "scale": questionnaire.scale,
            "items": [{"item_id": item.item_id, "text": item.text} for item in questionnaire.items],
        }
    )
    prompt = (_RESOURCE_DIR / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
    answers = validate_response(provider.complete(system=prompt, payload=payload), questionnaire)
    return AuthorEstimate(
        run_id=str(uuid4()),
        author_id=author_id,
        questionnaire_id=questionnaire.questionnaire_id,
        questionnaire_version=questionnaire.version,
        prompt_version=PROMPT_VERSION,
        provider=provider.name,
        selected_post_ids=[post.post_id for post in posts],
        post_limit=post_limit,
        item_estimates=answers,
        trait_estimates=summarize_traits(questionnaire, answers),
    )
