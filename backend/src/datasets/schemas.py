from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from src.accounts.models import User
from src.datasets.constants import DATASET_NAME_MAX_LENGTH
from src.datasets.models import Dataset
from src.datasets.types import IngestionReport
from src.shared.post_selection import PostFilter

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


class PopulationPosts(BaseModel):
    # None for authors without a population.
    population: str | None
    posts: int


class PeriodPosts(BaseModel):
    """The posts written in one month or year, by the population of their authors."""

    start: date
    posts_by_population: list[PopulationPosts]


class PostCountBucket(BaseModel):
    """The authors who wrote from min_posts to max_posts posts; None is no upper end."""

    min_posts: int
    max_posts: int | None
    authors: int


class DatasetStatsOut(BaseModel):
    """What the dataset page charts, before any analysis runs (FR-5)."""

    period: Literal["month", "year"]
    # Every period from the first post to the last, empty ones included.
    posts_over_time: list[PeriodPosts]
    posts_per_author: list[PostCountBucket]


class LanguagePosts(BaseModel):
    language: str
    posts: int


class PostScopeOut(BaseModel):
    """What a run's post filters choose from: the days and the languages of the dataset's posts."""

    # UTC days of created_at, as the date_range filter reads them.
    first_post_day: date
    last_post_day: date
    # By posts, most first, as the languages filter compares them: trimmed, without empty values
    # or ones too long to choose. None when the dataset did not map lang.
    languages: list[LanguagePosts] | None


class SelectionIn(BaseModel):
    """The posts a run would read before its samples: its params' filters and populations."""

    model_config = ConfigDict(extra="forbid")

    post_filters: list[PostFilter] | None = Field(default=None, min_length=1)
    # None: every author. A None inside the list: the authors without a population.
    populations: list[str | None] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _populations_are_unique(self) -> Self:
        if self.populations is not None and len(set(self.populations)) != len(self.populations):
            raise ValueError("each population may be chosen only once")
        return self
