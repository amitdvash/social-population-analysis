"""Upload test helpers; the fixtures live in ``conftest.py``."""

from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.datasets.ingestion import build_dataset
from src.datasets.models import Dataset
from src.datasets.types import ColumnMapping
from src.shared.post_selection import DateRange, Languages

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


# Posts of several days and languages, to filter (#252). IL is a1 and a3, US is a2 and a4; p5 is
# on 31 December 2020 in UTC, though 1 January 2021 in Israel.
DATED_AUTHORS_CSV = b"""author_id,username,country
a1,alice,IL
a2,bob,US
a3,carol,IL
a4,dan,US
"""
DATED_POSTS_CSV = b"""id,author,body,created_utc,lang
p1,a1,First of a1,2020-01-01T10:00:00Z,en
p2,a1,Second of a1,2021-06-01T10:00:00Z,he
p3,a2,First of a2,2021-06-02T10:00:00Z,en
p4,a2,Second of a2,2022-01-01T10:00:00Z,en
p5,a3,Only post of a3,2020-12-31T23:30:00Z,en
p6,a4,Only post of a4,2022-03-03T10:00:00Z,he
"""
DATED_MAPPING_JSON = """{
  "authors": {"author_id": "author_id", "username": "username", "population": "country"},
  "posts": {
    "post_id": "id", "author_id": "author", "text": "body", "created_at": "created_utc",
    "lang": "lang"
  }
}"""
IN_2021 = DateRange(first_day=date(2021, 1, 1), last_day=date(2021, 12, 31))
ENGLISH = Languages(languages=["en"])


def build_dated_dataset(tmp_path: Path) -> Path:
    """Ingest the dated dataset into tmp_path/0123abcd and return that folder."""
    (tmp_path / "authors.csv").write_bytes(DATED_AUTHORS_CSV)
    (tmp_path / "posts.csv").write_bytes(DATED_POSTS_CSV)
    dataset_dir = tmp_path / "0123abcd"
    mapping = ColumnMapping.model_validate_json(DATED_MAPPING_JSON)
    build_dataset(tmp_path / "authors.csv", tmp_path / "posts.csv", mapping, dataset_dir)
    return dataset_dir
