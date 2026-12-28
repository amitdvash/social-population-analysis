from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from src.clients.llm.registry import PROVIDERS
from src.datasets.models import Dataset
from src.datasets.service import upload_dataset
from src.datasets.types import ColumnMapping
from src.projects.types import ProjectAccess
from src.questionnaires import processor
from tests.conftest import TurnOnFeatures
from tests.datasets.helpers import AUTHORS_CSV, MAPPING_JSON, POSTS_CSV
from tests.questionnaires.helpers import FakeProvider, as_class


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> FakeProvider:
    """The provider of PARAMS, with no minimum text per author."""
    fake = FakeProvider()
    monkeypatch.setitem(PROVIDERS, "fake", as_class(fake))
    # Most tests use posts of a few words; the test of the minimum sets it back.
    monkeypatch.setattr(processor, "MIN_WORDS", 1)
    return fake


@pytest.fixture
def dataset(db_session: Session, access: ProjectAccess, data_dir: Path) -> Dataset:
    """The sample dataset, in which two authors have posts."""
    mapping = ColumnMapping.model_validate_json(MAPPING_JSON)
    uploaded, _ = upload_dataset(
        db_session, access, "Pilot tweets", BytesIO(AUTHORS_CSV), BytesIO(POSTS_CSV), mapping
    )
    return uploaded


@pytest.fixture(autouse=True)
def questionnaires_on(turn_on_features: TurnOnFeatures) -> None:
    turn_on_features("questionnaires")
