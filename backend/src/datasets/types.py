from pydantic import BaseModel, Field

from src.datasets.constants import RejectionReason


class AuthorColumnMapping(BaseModel):
    """Maps the uploaded authors file's columns to the canonical author fields."""

    author_id: str
    username: str | None = None
    population: str | None = None
    metadata_columns: list[str] = Field(default_factory=list)


class PostColumnMapping(BaseModel):
    """Maps the uploaded posts file's columns to the canonical post fields."""

    post_id: str
    author_id: str
    text: str
    created_at: str
    lang: str | None = None
    metadata_columns: list[str] = Field(default_factory=list)


class ColumnMapping(BaseModel):
    """The user-supplied mapping for one dataset upload, covering both files."""

    authors: AuthorColumnMapping
    posts: PostColumnMapping


class IngestionReport(BaseModel):
    """Summary of one ingestion run, shown to the user after upload."""

    authors_read: int
    authors_kept: int
    posts_read: int
    posts_kept: int
    rejected_authors: dict[RejectionReason, int]
    rejected_posts: dict[RejectionReason, int]
    # Both None when no population column was mapped.
    population_counts: dict[str, int] | None
    authors_without_population: int | None
