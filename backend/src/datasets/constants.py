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

# FR-6: a study compares two to four groups, e.g. doctors and nurses.
MAX_POPULATIONS = 4

# Per file, as the upload screen promises ("CSV, up to 10 GB"). nginx allows the same
# for the whole request, both files together
# (infra/nginx/templates/https/site.conf.template).
MAX_UPLOAD_FILE_BYTES = 10 * 1024**3

# Fixed, as in the Figma "Dataset details" frame, so two datasets can be compared. The
# last bucket has no upper end.
POSTS_PER_AUTHOR_BUCKETS: tuple[tuple[int, int | None], ...] = (
    (1, 10),
    (11, 50),
    (51, 100),
    (101, 250),
    (251, 500),
    (501, None),
)

# Over this many months, the posts chart counts per year, so its bars stay readable.
MAX_MONTHS_ON_CHART = 48
