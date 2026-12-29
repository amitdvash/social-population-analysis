from collections.abc import Sequence
from typing import Literal, Protocol, Self, runtime_checkable

import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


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


class BatchResult(BaseModel):
    """The output rows of processing one Batch, as one Arrow table with that batch's index."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    index: int = Field(ge=0, strict=True)
    table: pa.Table


class RunSummary(BaseModel):
    """How many batches one run processed and how many it skipped as already complete."""

    model_config = ConfigDict(frozen=True)

    processed: int = Field(ge=0, strict=True)
    skipped: int = Field(ge=0, strict=True)


class PopulationCount(BaseModel):
    """The authors and posts of one population in a selection of posts."""

    # None for the authors without a population.
    population: str | None
    authors: int
    posts: int


class SelectionCount(BaseModel):
    """The authors with a selected post and the selected posts, in all and per population."""

    authors: int
    posts: int
    populations: list[PopulationCount]

    def of_populations(self, populations: Sequence[str | None]) -> Self:
        """Return the count of these populations only, in this order; one not here counts 0."""
        found = {count.population: count for count in self.populations}
        chosen = [
            found.get(name, PopulationCount(population=name, authors=0, posts=0))
            for name in populations
        ]
        return type(self)(
            authors=sum(count.authors for count in chosen),
            posts=sum(count.posts for count in chosen),
            populations=chosen,
        )


class RunMetadata(BaseModel):
    """What one run's results depend on; a stored run resumes only if every field matches.

    The exception is selection, which only describes what the run reads.
    """

    model_config = ConfigDict(frozen=True)

    dataset_id: str = Field(min_length=1)
    batch_unit: Literal["POST", "AUTHOR"]
    batch_size: int = Field(gt=0, strict=True)
    authors_per_batch: int | None = Field(default=None, gt=0, strict=True)
    processor_id: str = Field(min_length=1)
    # Params and provenance (ADR 0005). Empty by default, so older metadata.json files load.
    config: dict[str, JsonValue] = Field(default_factory=dict)
    # What the run reads, counted when it starts. None in a run from before it was recorded.
    selection: SelectionCount | None = None

    @model_validator(mode="after")
    def _authors_per_batch_matches_batch_unit(self) -> Self:
        if (self.batch_unit == "AUTHOR") != (self.authors_per_batch is not None):
            raise ValueError("authors_per_batch is required for AUTHOR and must be null for POST")
        return self

    def is_same_run(self, other: "RunMetadata") -> bool:
        """Whether other describes the same run, whatever either recorded as its selection.

        The selection follows from the rest, so it never tells two runs apart, and a run
        recorded before the selection was must still resume.
        """
        return self.model_dump(exclude={"selection"}) == other.model_dump(exclude={"selection"})


@runtime_checkable
class ReportProgress(Protocol):
    """How a batched run reports its progress: batches done, and the total once known.

    An exception it raises stops the run before the next batch; a RunStoppingError lets the
    batches in flight finish and be saved first. Runtime checkable, since
    Pydantic checks the callbacks in a job's context.
    """

    def __call__(
        self, done: int, total: int | None, *, starts_new_batches: bool = False
    ) -> None: ...
