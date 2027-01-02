import random
import secrets
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Literal, Self

import pyarrow as pa
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    SerializerFunctionWrapHandler,
    ValidationError,
    model_serializer,
    model_validator,
)

from src.datasets.parquet_dao import ParquetDAO
from src.shared.batch_source import AuthorBatchSource, PostBatchSource
from src.shared.exceptions import PopulationWithoutAuthorsError, RunConfigChangedError
from src.shared.pipeline import Processor, run_pipeline
from src.shared.post_selection import PostFilter, PostSelection
from src.shared.result_store import (
    ParquetResultStore,
    RunMetadataMismatchError,
    read_run_metadata,
)
from src.shared.types import Batch, BatchResult, ReportProgress, RunMetadata, RunSummary

_IDENTITY_COLUMNS = ("author_id", "post_id")


class PopulationChoice(BaseModel):
    """One population a run analyzes, and how many of its authors."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # None: the authors without a population.
    population: str | None
    # None: all of them; otherwise a random sample of this many.
    authors: int | None = Field(default=None, ge=1)


class AnalysisParams(BaseModel):
    """Parameters every analysis run takes; a module's run parameters subclass it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Fields added after runs were already saved.
    omitted_when_unset: ClassVar[tuple[str, ...]] = ("populations", "sample_seed", "post_filters")

    dataset_id: int
    # None: every author. Otherwise only these populations, each in full or as a sample.
    populations: list[PopulationChoice] | None = Field(default=None, min_length=1)
    # Draws the samples. Set when the run is queued, so a resume draws the same authors.
    sample_seed: int | None = None
    # None: every post of the chosen authors. Otherwise only the posts that meet every filter.
    post_filters: list[PostFilter] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _populations_are_unique(self) -> Self:
        if self.populations is not None:
            names = [choice.population for choice in self.populations]
            if len(set(names)) != len(names):
                raise ValueError("each population may be chosen only once")
        return self

    @model_serializer(mode="wrap")
    def _omit_unused_choice(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Runs queued before these fields existed stored their params without them. Leaving
        # them out when unused keeps those params, which a resume compares, the same.
        data: dict[str, Any] = handler(self)
        for name in self.omitted_when_unset:
            if data.get(name) is None:
                data.pop(name, None)
        return data

    @property
    def samples_authors(self) -> bool:
        """Whether some population is analyzed as a random sample."""
        return any(choice.authors is not None for choice in self.populations or [])


def with_sample_seed[P: AnalysisParams](params: P) -> P:
    """Return params with a seed for its samples: its own, or one drawn now."""
    if not params.samples_authors or params.sample_seed is not None:
        return params
    return params.model_copy(update={"sample_seed": secrets.randbelow(2**31)})


def choose_authors(
    authors: Iterable[tuple[int, str | None]],
    populations: Sequence[PopulationChoice],
    seed: int | None,
) -> list[int]:
    """Return the author_seqs a run analyzes, in order.

    Args:
        authors: (author_seq, population) of every author who kept a post.
        populations: what the run's params chose.
        seed: draws each sample; the same seed and authors give the same sample.

    Raises:
        PopulationWithoutAuthorsError: a chosen population has no author in authors.
        ValueError: a population is sampled without a seed.
    """
    by_population: dict[str | None, list[int]] = defaultdict(list)
    for author_seq, population in authors:
        by_population[population].append(author_seq)
    chosen: list[int] = []
    for choice in populations:
        candidates = sorted(by_population.get(choice.population, []))
        if not candidates:
            raise PopulationWithoutAuthorsError(choice.population)
        if choice.authors is not None and choice.authors < len(candidates):
            if seed is None:
                raise ValueError("a sample of authors needs a sample_seed")
            # Seeded per population, so one population's sample does not depend on the others.
            rng = random.Random(f"{seed}:{choice.population}")
            candidates = rng.sample(candidates, choice.authors)
        chosen.extend(candidates)
    return sorted(chosen)


@dataclass(frozen=True)
class AnalysisModule:
    """What an analysis module declares so the shared code can run it (ADR 0005).

    Raises:
        ValueError: At construction, if the result schema or the batch sizes are invalid.
    """

    name: str  # its key in JOB_TYPES
    version: str  # bump when the same input may give different output
    params_model: type[AnalysisParams]
    batch_unit: Literal["POST", "AUTHOR"]
    batch_size: int
    result_schema: pa.Schema
    authors_per_batch: int | None = None

    def __post_init__(self) -> None:
        if self.batch_unit not in ("POST", "AUTHOR"):
            raise ValueError(f"batch_unit must be POST or AUTHOR, got {self.batch_unit!r}")
        if self.batch_size <= 0:
            raise ValueError(f"batch_size must be positive, got {self.batch_size}")
        if self.batch_unit == "AUTHOR":
            if self.authors_per_batch is None or self.authors_per_batch <= 0:
                raise ValueError(
                    f"authors_per_batch must be positive for AUTHOR, got {self.authors_per_batch}"
                )
        elif self.authors_per_batch is not None:
            raise ValueError("authors_per_batch must be None for POST")
        names = self.result_schema.names
        if len(set(names)) != len(names):
            raise ValueError(f"result_schema has duplicate column names: {names}")
        _check_identity_column(self.result_schema, "author_id", required=True)
        _check_identity_column(self.result_schema, "post_id", required=self.batch_unit == "POST")

    @property
    def processor_id(self) -> str:
        return f"{self.name}@{self.version}"


def parse_run_params[P: AnalysisParams](
    params_model: type[P], raw: dict[str, Any], run_dir: Path
) -> P:
    """Validate a job's stored params, as a handler does before run_analysis.

    Raises:
        RunConfigChangedError: They no longer validate, but the run in run_dir started with
            exactly these params, so params_model changed since.
        ValidationError: They are invalid for any other reason, or run_dir's metadata.json is.
    """
    try:
        return params_model.model_validate(raw)
    except ValidationError as exc:
        # Only a run's own metadata proves these params once validated; without it a
        # deployment cannot be told from corrupted params.
        stored = read_run_metadata(run_dir)
        if stored is not None and stored.config.get("params") == raw:
            raise RunConfigChangedError() from exc
        raise


def run_analysis[P: AnalysisParams](
    module: AnalysisModule,
    params: P,
    dataset_dir: Path,
    provenance: dict[str, JsonValue],
    build_processor: Callable[[P], Processor],
    run_dir: Path,
    report_progress: ReportProgress,
    *,
    max_in_flight: Callable[[], int] = lambda: 1,
) -> RunSummary:
    """Run a module's processor over a dataset and save each batch's result in run_dir.

    Reads only the posts params.post_filters keep, of the authors params.populations
    chooses, and records how many in the run's metadata. Resumes the run already in run_dir,
    skipping the batches it saved. Calls build_processor once, only after the chosen
    populations have authors and run_dir accepted the run's metadata, so a run that has no
    one to analyze in a chosen population, or cannot resume, fails before any model or
    provider is loaded. Calls report_progress(done, total) after every batch, and once with
    starts_new_batches before the first batch that is not saved yet. An exception it raises
    stops the run before the next batch.

    Args:
        max_in_flight: See run_pipeline. Above 1, the processor must be thread-safe.

    Raises:
        RunConfigChangedError: run_dir holds a run with other metadata.
        PopulationWithoutAuthorsError: params chose a population with no author with a post
            the filters keep.
        ValueError: The processor returned a table that does not match module.result_schema.
    """
    dao = ParquetDAO(dataset_dir, module.batch_size)
    post_filters = params.post_filters or []
    author_seqs = (
        None
        if params.populations is None
        else choose_authors(
            dao.list_author_populations(post_filters), params.populations, params.sample_seed
        )
    )
    selection = PostSelection(author_seqs, post_filters)
    metadata = RunMetadata(
        dataset_id=dataset_dir.name,
        batch_unit=module.batch_unit,
        batch_size=module.batch_size,
        authors_per_batch=module.authors_per_batch,
        processor_id=module.processor_id,
        config={"params": params.model_dump(mode="json"), "provenance": provenance},
        selection=dao.count_selection(selection),
    )
    try:
        store = ParquetResultStore(run_dir, metadata)
    except RunMetadataMismatchError as exc:
        raise RunConfigChangedError() from exc
    process = build_processor(params)
    source: PostBatchSource | AuthorBatchSource
    if module.batch_unit == "POST":
        source, total = PostBatchSource(dao, selection), dao.num_batches(selection)
    else:
        assert module.authors_per_batch is not None
        source = AuthorBatchSource(dao, module.authors_per_batch, selection)
        total = source.num_batches()

    def process_and_check(batch: Batch) -> BatchResult:
        result = process(batch)
        _check_result(module, result.table)
        return result

    return run_pipeline(
        source.iter_batches(),
        process_and_check,
        store,
        on_batch_done=lambda done: report_progress(done, total),
        on_first_new_batch=lambda done: report_progress(done, total, starts_new_batches=True),
        max_in_flight=max_in_flight,
    )


def _check_result(module: AnalysisModule, table: pa.Table) -> None:
    if not table.schema.equals(module.result_schema, check_metadata=False):
        raise ValueError(
            f"{module.processor_id} returned schema {table.schema}, expected {module.result_schema}"
        )
    # pyarrow does not enforce nullable=False, so the identity columns can still hold nulls.
    for name in _IDENTITY_COLUMNS:
        if name in table.column_names and table[name].null_count:
            raise ValueError(f"{module.processor_id} returned nulls in {name}")


def _check_identity_column(schema: pa.Schema, name: str, *, required: bool) -> None:
    index = schema.get_field_index(name)
    if index == -1:
        if required:
            raise ValueError(f"result_schema must have a {name} column")
        return
    field = schema.field(index)
    if field.type != pa.string() or field.nullable:
        raise ValueError(f"result_schema's {name} must be a non-nullable string, got {field}")
