from pydantic import BaseModel, ConfigDict


class TextRecord(BaseModel):
    """One text and the ids that identify it, for code that works on a single text."""

    model_config = ConfigDict(frozen=True)

    post_id: str
    author_id: str
    text: str
