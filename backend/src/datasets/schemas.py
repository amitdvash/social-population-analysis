from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, StringConstraints

from src.accounts.models import User
from src.datasets.constants import DATASET_NAME_MAX_LENGTH
from src.datasets.models import Dataset
from src.datasets.types import IngestionReport

# Unique within the project; the service checks that.
DatasetName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=DATASET_NAME_MAX_LENGTH)
]


class DatasetUploader(BaseModel):
    user_id: int
    full_name: str


class DatasetOut(BaseModel):
    """A dataset as the API returns it; the column mapping and storage path stay internal."""

    id: int
    project_id: int
    name: str
    uploaded_by: DatasetUploader
    created_at: datetime
    report: IngestionReport

    @classmethod
    def from_dataset(cls, dataset: Dataset, uploader: User) -> Self:
        return cls(
            id=dataset.id,
            project_id=dataset.project_id,
            name=dataset.name,
            uploaded_by=DatasetUploader(user_id=uploader.id, full_name=uploader.full_name),
            created_at=dataset.created_at,
            report=IngestionReport.model_validate(
                {
                    "authors_read": dataset.authors_read,
                    "authors_kept": dataset.authors_kept,
                    "posts_read": dataset.posts_read,
                    "posts_kept": dataset.posts_kept,
                    "rejected_authors": dataset.rejected_authors,
                    "rejected_posts": dataset.rejected_posts,
                    "population_counts": dataset.population_counts,
                    "authors_without_population": dataset.authors_without_population,
                }
            ),
        )
