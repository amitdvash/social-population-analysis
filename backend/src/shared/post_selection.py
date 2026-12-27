from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Annotated, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

LANGUAGE_CODE_MAX_LENGTH = 35
LanguageCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=LANGUAGE_CODE_MAX_LENGTH),
]


class PostFilterBase(BaseModel, ABC):
    """A condition every post a run reads must meet, checked in the dataset query (ADR 0005).

    A new filter is one subclass with a `kind` literal, added to PostFilter.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Tells the filters apart in params; each subclass narrows it to one Literal.
    kind: str
    # An optional canonical post column the filter reads. A dataset that did not map it holds
    # only nulls there, so the filter is refused for it rather than matching nothing.
    mapped_column: ClassVar[str | None] = None

    @abstractmethod
    def predicate(self) -> tuple[str, list[object]]:
        """Return a SQL condition over the canonical post columns, and its `?` values.

        The SQL is fixed text: every value the user chose is bound, never written into it.
        """


class DateRange(PostFilterBase):
    """Posts written from first_day to last_day, both included, in UTC; one end may be open."""

    kind: Literal["date_range"] = "date_range"
    first_day: date | None = None
    last_day: date | None = None

    @model_validator(mode="after")
    def _is_a_range(self) -> Self:
        if self.first_day is None and self.last_day is None:
            raise ValueError("a date range needs a first_day, a last_day or both")
        if self.first_day and self.last_day and self.first_day > self.last_day:
            raise ValueError("first_day must not be after last_day")
        return self

    def predicate(self) -> tuple[str, list[object]]:
        # created_at is stored in UTC; read as UTC whatever the session's time zone.
        day = "timezone('UTC', created_at)::DATE"
        if self.first_day is None:
            return f"{day} <= ?", [self.last_day]
        if self.last_day is None:
            return f"{day} >= ?", [self.first_day]
        return f"{day} BETWEEN ? AND ?", [self.first_day, self.last_day]


class Languages(PostFilterBase):
    """Posts whose lang is one of these codes, ignoring whitespace around the dataset's value."""

    kind: Literal["languages"] = "languages"
    mapped_column: ClassVar[str | None] = "lang"
    languages: list[LanguageCode] = Field(min_length=1)

    def predicate(self) -> tuple[str, list[object]]:
        # The codes are stripped too (LanguageCode), so "en " in the data matches "en".
        return "trim(lang) IN (SELECT unnest(?::VARCHAR[]))", [self.languages]


PostFilter = Annotated[DateRange | Languages, Field(discriminator="kind")]


@dataclass(frozen=True)
class PostSelection:
    """The posts a run reads: those of the chosen authors that meet every filter."""

    # None: every author.
    author_seqs: Sequence[int] | None = None
    post_filters: Sequence[PostFilterBase] = ()


EVERY_POST = PostSelection()
