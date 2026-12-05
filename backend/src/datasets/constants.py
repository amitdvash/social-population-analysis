from enum import StrEnum


class RejectionReason(StrEnum):
    """Why a row was dropped during ingestion."""

    UNKNOWN_AUTHOR = "unknown_author"
    EMPTY_TEXT = "empty_text"
    INVALID_TIMESTAMP = "invalid_timestamp"
    DUPLICATE_ID = "duplicate_id"
    MISSING_POST_ID = "missing_post_id"
    MISSING_AUTHOR_ID = "missing_author_id"


DATASET_NAME_MAX_LENGTH = 100

# Per file, as the upload screen promises ("CSV, up to 5 GB"). nginx allows twice this
# per request, for the two files (infra/nginx/default.conf).
MAX_UPLOAD_FILE_BYTES = 5 * 1024**3
