from pydantic import BaseModel, Field, JsonValue

MAX_PAGE_SIZE = 100
# Keeps (page - 1) * page_size far inside Postgres's BIGINT OFFSET; an absurd page
# number is a 422, not a database error.
MAX_PAGE = 1_000_000


class ErrorResponse(BaseModel):
    """Body of every error the API returns: domain errors, invalid input and HTTP errors."""

    code: str
    message: str
    # Structured data the frontend can show: the invalid fields of a validation error,
    # or what a domain error attaches (e.g. an ingestion report).
    details: JsonValue | None = None


class FieldError(BaseModel):
    """One invalid field in a request, as listed in a validation error's ``details``."""

    location: str
    field: str
    message: str


class PageParams(BaseModel):
    """Query parameters of a paginated list endpoint; 1-based page number."""

    page: int = Field(default=1, ge=1, le=MAX_PAGE)
    page_size: int = Field(default=20, ge=1, le=MAX_PAGE_SIZE)


class Page[T](BaseModel):
    """One page of a list, with the total count across all pages."""

    items: list[T]
    total: int
    page: int
    page_size: int
