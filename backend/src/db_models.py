import importlib
from pathlib import Path

# backend/src/db_models.py -> backend/src is its parent.
SRC_DIR = Path(__file__).resolve().parent


def import_all_models() -> None:
    """Import every ``src/<module>/models.py`` so its tables register on ``Base.metadata``.

    Alembic compares the database only with tables it can see; a model left unimported
    would look deleted and autogenerate would drop its table.
    """
    for models_file in sorted(SRC_DIR.glob("*/models.py")):
        importlib.import_module(f"src.{models_file.parent.name}.models")
