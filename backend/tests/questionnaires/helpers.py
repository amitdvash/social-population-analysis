"""Questionnaire test helpers; the fixtures live in ``conftest.py``."""

import json
from collections.abc import Callable
from typing import override

from pydantic import SecretStr

from src.clients.llm.base import LLMProvider
from src.clients.llm.types import LLMReply, ModelPrice, RecommendedModel
from src.jobs.types import LLMChoice
from src.questionnaires.schemas import QuestionnaireRunParams

PARAMS = QuestionnaireRunParams(
    dataset_id=1,
    questionnaire_id="big_five_demo",
    provider="fake",
    model="test-model",
    min_words=1,
)
LLM = LLMChoice(provider=PARAMS.provider, model=PARAMS.model)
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

    label = "Fake"
    needs_api_key = False
    sends_posts_out = False
    options = {"temperature": 0}

    def __init__(self, respond: Callable[[], str] = reply) -> None:
        self.respond = respond
        self.revision = "sha-1"
        self.unavailable: str | None = None
        self.model_reported: str | None = "test-model-0125"
        self.calls: list[dict[str, str]] = []
        # Apart from the calls, which tests compare whole.
        self.api_keys: list[str | None] = []

    @override
    def complete(
        self, *, model: str, system: str, user: str, api_key: SecretStr | None = None
    ) -> LLMReply:
        self.api_keys.append(api_key.get_secret_value() if api_key else None)
        self.calls.append({"model": model, "system": system, "user": user})
        return LLMReply(self.respond(), self.model_reported)

    @override
    def unavailable_reason(self, model: str) -> str | None:
        return self.unavailable

    @override
    def model_revision(self, model: str) -> str | None:
        return self.revision


def outside_provider(label: str, model: str, model_id: str = "shared-model") -> FakeProvider:
    """An outside provider that takes each user's own key and offers one model."""

    class Outside(FakeProvider):
        needs_api_key = True
        sends_posts_out = True
        options = {"temperature": 0, "only_for": label}
        recommended_models = (
            RecommendedModel(model_id=model_id, model=model, label="Shared", price=ModelPrice.PAID),
        )

    Outside.label = label
    provider = Outside()
    provider.revision = None
    return provider


def as_class(provider: FakeProvider) -> type[LLMProvider]:
    """Return a class for ``PROVIDERS`` whose only instance is this provider."""

    class Registered(type(provider)):
        def __new__(cls) -> FakeProvider:
            return provider

    return Registered
