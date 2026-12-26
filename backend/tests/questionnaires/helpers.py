"""Questionnaire test helpers; the fixtures live in ``conftest.py``."""

import json
from collections.abc import Callable
from typing import override

from pydantic import SecretStr

from src.clients.llm.base import LLMProvider
from src.questionnaires.schemas import QuestionnaireRunParams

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

    options = {"temperature": 0}

    def __init__(self, respond: Callable[[], str] = reply) -> None:
        self.respond = respond
        self.revision = "sha-1"
        self.unavailable: str | None = None
        self.calls: list[dict[str, str]] = []

    @override
    def complete(
        self, *, model: str, system: str, user: str, api_key: SecretStr | None = None
    ) -> str:
        self.calls.append({"model": model, "system": system, "user": user})
        return self.respond()

    @override
    def unavailable_reason(self, model: str) -> str | None:
        return self.unavailable

    @override
    def model_revision(self, model: str) -> str:
        return self.revision
