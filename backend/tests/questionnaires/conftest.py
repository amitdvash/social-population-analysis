import pytest

from src.clients.llm.registry import PROVIDERS
from src.questionnaires import processor
from tests.questionnaires.helpers import FakeProvider


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> FakeProvider:
    """The provider of PARAMS, with no minimum text per author."""
    fake = FakeProvider()
    monkeypatch.setitem(PROVIDERS, "fake", lambda: fake)
    # Most tests use posts of a few words; the test of the minimum sets it back.
    monkeypatch.setattr(processor, "MIN_WORDS", 1)
    return fake
