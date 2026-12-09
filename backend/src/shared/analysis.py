from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pyarrow as pa
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from src.datasets.parquet_dao import ParquetDAO
from src.shared.batch_source import AuthorBatchSource, PostBatchSource
from src.shared.exceptions import RunConfigChangedError
from src.shared.pipeline import Processor, run_pipeline
from src.shared.result_store import (
    ParquetResultStore,
    RunMetadataMismatchError,
    read_run_metadata,
)
from src.shared.types import Batch, BatchResult, RunMetadata, RunSummary

_IDENTITY_COLUMNS = ("author_id", "post_id")


class AnalysisParams(BaseModel):
    """Parameters every analysis run takes; a module's run parameters subclass it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: int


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
    report_progress: Callable[[int, int | None], None],
) -> RunSummary:
    """Run a module's processor over a dataset and save each batch's result in run_dir.

    Resumes the run already in run_dir, skipping the batches it saved. Calls
    build_processor once, only after run_dir accepted the run's metadata, so a run that
    cannot resume fails before any model or provider is loaded. Calls
    report_progress(done, total) after every batch; total is None for AUTHOR. An
    exception it raises stops the run before the next batch.

    Raises:
        RunConfigChangedError: run_dir holds a run with other metadata.
        ValueError: The processor returned a table that does not match module.result_schema.
    """
    metadata = RunMetadata(
        dataset_id=dataset_dir.name,
        batch_unit=module.batch_unit,
        batch_size=module.batch_size,
        authors_per_batch=module.authors_per_batch,
        processor_id=module.processor_id,
        config={"params": params.model_dump(mode="json"), "provenance": provenance},
    )
    try:
        store = ParquetResultStore(run_dir, metadata)
    except RunMetadataMismatchError as exc:
        raise RunConfigChangedError() from exc
    process = build_processor(params)
    dao = ParquetDAO(dataset_dir, module.batch_size)
    source: PostBatchSource | AuthorBatchSource
    total: int | None
    if module.batch_unit == "POST":
        source, total = PostBatchSource(dao), dao.num_batches()
    else:
        assert module.authors_per_batch is not None
        source, total = AuthorBatchSource(dao, module.authors_per_batch), None

    def process_and_check(batch: Batch) -> BatchResult:
        result = process(batch)
        _check_result(module, result.table)
        return result

    return run_pipeline(
        source.iter_batches(),
        process_and_check,
        store,
        on_batch_done=lambda done: report_progress(done, total),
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
