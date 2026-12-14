from pathlib import Path

import pytest

from src.config import settings
from tests.emotions.fake_models import FakeModel, write_fake_models


@pytest.fixture
def fake_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FakeModel, FakeModel]:
    """Fake sentiment and emotions models in a models folder that settings point at."""
    monkeypatch.setattr(settings, "models_dir", tmp_path)
    return write_fake_models(tmp_path)
