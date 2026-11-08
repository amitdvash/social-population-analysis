import json
from pathlib import Path

from src.datasets.types import ColumnMapping


def load_mapping(path: Path) -> ColumnMapping:
    """Parse a dataset's column mapping from a JSON file.

    A local-development convenience so the same ColumnMapping doesn't have to be
    hand-written in code for every dataset. Once the upload endpoint exists, the
    mapping belongs in Postgres alongside the rest of that dataset's registry row,
    not in a file; this loader is not meant to carry over to that path.

    Raises:
        pydantic.ValidationError: The file's shape doesn't match ColumnMapping.
    """
    return ColumnMapping.model_validate(json.loads(path.read_text()))
