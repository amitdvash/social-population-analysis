"""Upload test helpers; the fixtures live in ``conftest.py``."""

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.datasets.models import Dataset

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"
AUTHORS_CSV = (FIXTURES / "authors.csv").read_bytes()
POSTS_CSV = (FIXTURES / "posts.csv").read_bytes()
MAPPING_JSON = (FIXTURES / "mapping.json").read_text()

# What build_dataset reports for the sample files (see test_ingestion.py).
SAMPLE_REPORT = {
    "authors_read": 3,
    "authors_kept": 3,
    "posts_read": 7,
    "posts_kept": 3,
    "rejected_authors": {},
    "rejected_posts": {
        "empty_text": 1,
        "duplicate_id": 1,
        "unknown_author": 1,
        "invalid_timestamp": 1,
    },
    "population_counts": None,
    "authors_without_population": None,
}


def saved_files(data_dir: Path) -> list[Path]:
    """Return every file under DATA_DIR/datasets, staging included."""
    return sorted(path for path in (data_dir / "datasets").rglob("*") if path.is_file())


def dataset_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Dataset)) or 0
