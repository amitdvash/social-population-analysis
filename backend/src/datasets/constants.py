from enum import StrEnum


class RejectionReason(StrEnum):
    """Why a row was dropped during ingestion."""

    UNKNOWN_AUTHOR = "unknown_author"
    EMPTY_TEXT = "empty_text"
    INVALID_TIMESTAMP = "invalid_timestamp"
    DUPLICATE_ID = "duplicate_id"
    MISSING_POST_ID = "missing_post_id"
    MISSING_AUTHOR_ID = "missing_author_id"


class BatchUnit(StrEnum):
    """Which table a batch index is cut over in parquet_dao."""

    AUTHOR = "author"
    POST = "post"
