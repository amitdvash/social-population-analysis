from pathlib import Path

import pytest

from src import db_models


def test_import_all_models_imports_each_module_models_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for relative_path in ["accounts/models.py", "projects/models.py", "jobs/service.py"]:
        (tmp_path / relative_path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative_path).touch()
    imported: list[str] = []
    monkeypatch.setattr(db_models, "SRC_DIR", tmp_path)
    monkeypatch.setattr(db_models.importlib, "import_module", imported.append)

    db_models.import_all_models()

    assert imported == ["src.accounts.models", "src.projects.models"]
