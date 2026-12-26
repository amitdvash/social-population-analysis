from src.datasets.constants import MAX_POPULATIONS, MAX_UPLOAD_FILE_BYTES
from src.datasets.types import IngestionReport
from src.exceptions import AppError


class UnknownColumnError(AppError):
    """A column named in the user's mapping does not exist in the uploaded file."""

    status_code = 422
    code = "unknown_column"


class TooManyPopulationsError(AppError):
    """The mapped population column has more distinct values than MAX_POPULATIONS."""

    status_code = 422
    code = "too_many_populations"

    def __init__(self, column: str, distinct_values: int) -> None:
        super().__init__(
            f"The population column {column!r} has {distinct_values} distinct values; at most "
            f"{MAX_POPULATIONS} are allowed. Choose another column, or no population column."
        )


class DatasetNameTakenError(AppError):
    """The project already has a dataset with this name."""

    status_code = 409
    code = "dataset_name_taken"

    def __init__(self) -> None:
        super().__init__("This project already has a dataset with this name.")


class FileTooLargeError(AppError):
    """One uploaded file is over MAX_UPLOAD_FILE_BYTES."""

    status_code = 413
    code = "file_too_large"

    def __init__(self, file_label: str) -> None:
        super().__init__(f"The {file_label} is larger than {MAX_UPLOAD_FILE_BYTES // 1024**3} GB.")


class UnreadableCsvError(AppError):
    """DuckDB could not parse an uploaded file as CSV.

    The message names no file: DuckDB's own error holds the server's staging path, so
    it goes only to the exception chain, never to the client.
    """

    status_code = 422
    code = "unreadable_csv"

    def __init__(self) -> None:
        super().__init__(
            "Couldn't read the uploaded files as CSV. Both must be UTF-8, comma-separated, "
            "with a header row."
        )


class NoPostsKeptError(AppError):
    """Every post was rejected, so the dataset would be empty; the report says why."""

    status_code = 422
    code = "no_posts_kept"

    def __init__(self, report: IngestionReport) -> None:
        super().__init__(
            "No posts were left after validation. The report shows why each was rejected.",
            details=report.model_dump(mode="json"),
        )


class DatasetNotFoundError(AppError):
    """No dataset with this id in this project; one from another project is not found either."""

    status_code = 404
    code = "dataset_not_found"

    def __init__(self) -> None:
        super().__init__("Dataset not found.")


class FilterColumnNotMappedError(AppError):
    """A post filter reads a column the dataset's upload did not map, so it holds no values."""

    status_code = 422
    code = "filter_column_not_mapped"

    def __init__(self, kind: str, column: str) -> None:
        super().__init__(
            f"This dataset's upload did not map a {column} column, so its posts can't be "
            f"filtered by {kind.replace('_', ' ')}. Remove that filter."
        )
