import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field


class TextRecord(BaseModel):
    """One text and the ids that identify it, for code that works on a single text."""

    model_config = ConfigDict(frozen=True)

    post_id: str
    author_id: str
    text: str


class Batch(BaseModel):
    """One Arrow table of dataset rows processed together, at position index within a run."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    index: int = Field(ge=0, strict=True)
    table: pa.Table
