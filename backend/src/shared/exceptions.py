from pydantic import JsonValue

from src.exceptions import AppError


class RunConfigChangedError(AppError):
    """A run cannot resume: what its results depend on changed since it started."""

    status_code = 409
    code = "run_config_changed"

    def __init__(self) -> None:
        super().__init__(
            "The analysis settings changed since this run started, so it can't be resumed. "
            "Start a new run."
        )


class PopulationWithoutAuthorsError(AppError):
    """A run chose a population that has no author with posts in its dataset."""

    status_code = 422
    code = "population_without_authors"

    def __init__(self, population: str | None) -> None:
        name = "the authors without a population" if population is None else population
        super().__init__(
            f"The dataset has no authors with posts in {name}. Start a new run without it."
        )


class SelectionWithoutPostsError(AppError):
    """A run's post filters keep no post of the authors it chose, so it has nothing to read."""

    status_code = 422
    code = "selection_without_posts"

    def __init__(self) -> None:
        super().__init__(
            "No post of the chosen authors matches the run's filters. Change the filters "
            "and start the run again."
        )


class NotExportableToExcelError(AppError):
    """A table is over an Excel limit; the same table can be downloaded as CSV."""

    status_code = 422
    code = "not_exportable_to_excel"

    def __init__(self, reason: str, details: JsonValue) -> None:
        super().__init__(f"{reason} Download it as CSV instead.", details=details)
