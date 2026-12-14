from pathlib import Path

import pytest

from src.config import settings


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A DATA_DIR of the test's own, so uploads never touch the developer's data."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    return tmp_path
