"""Test-only analysis modules, written the way ADR 0005's example module is.

``MODULE`` scores each post by the length of its text, and ``AUTHOR_MODULE`` lists those
lengths per author. The ``example_modules`` fixture registers ``run`` and ``run_author`` in
JOB_TYPES by import path, as a real module's line would be.
"""

from collections.abc import Callable

import pyarrow as pa
import pyarrow.compute as pc
from pydantic import JsonValue

from src.clients.postgres import SessionLocal
from src.datasets.service import resolve_dataset
from src.jobs.types import JobContext
from src.shared.analysis import AnalysisModule, AnalysisParams, parse_run_params, run_analysis
from src.shared.pipeline import Processor
from src.shared.types import Batch, BatchResult

RESULT_SCHEMA = pa.schema(
    [
        pa.field("post_id", pa.string(), nullable=False),
        pa.field("author_id", pa.string(), nullable=False),
        pa.field("text_length", pa.int32()),
    ]
)

AUTHOR_RESULT_SCHEMA = pa.schema(
    [
        pa.field("author_id", pa.string(), nullable=False),
        pa.field("text_lengths", pa.list_(pa.int32())),
    ]
)


class ExampleRunParams(AnalysisParams):
    pass


MODULE = AnalysisModule(
    name="example",
    version="1",
    params_model=ExampleRunParams,
    batch_unit="POST",
    batch_size=1,
    result_schema=RESULT_SCHEMA,
)
AUTHOR_MODULE = AnalysisModule(
    name="author_example",
    version="2",
    params_model=ExampleRunParams,
    batch_unit="AUTHOR",
    batch_size=10,
    authors_per_batch=1,
    result_schema=AUTHOR_RESULT_SCHEMA,
)


def build_processor(params: ExampleRunParams) -> Processor:
    def process(batch: Batch) -> BatchResult:
        table = pa.table(
            {
                "post_id": batch.table["post_id"],
                "author_id": batch.table["author_id"],
                "text_length": pc.utf8_length(batch.table["text"]),
            },
            schema=RESULT_SCHEMA,
        )
        return BatchResult(index=batch.index, table=table)

    return process


def build_author_processor(params: ExampleRunParams) -> Processor:
    def process(batch: Batch) -> BatchResult:
        lengths = pc.utf8_length(batch.table["text"]).to_pylist()
        # One author per batch.
        rows = [{"author_id": batch.table["author_id"][0].as_py(), "text_lengths": lengths}]
        return BatchResult(
            index=batch.index, table=pa.Table.from_pylist(rows, schema=AUTHOR_RESULT_SCHEMA)
        )

    return process


def run(context: JobContext) -> None:
    _run(context, MODULE, {}, build_processor)


def run_author(context: JobContext) -> None:
    _run(context, AUTHOR_MODULE, {"prompt_version": "3"}, build_author_processor)


def _run(
    context: JobContext,
    module: AnalysisModule,
    provenance: dict[str, JsonValue],
    build: Callable[[ExampleRunParams], Processor],
) -> None:
    params = parse_run_params(ExampleRunParams, context.params, context.run_dir)
    with SessionLocal() as session:
        dataset_dir = resolve_dataset(session, context.project_id, params.dataset_id)
    run_analysis(
        module,
        params,
        dataset_dir=dataset_dir,
        provenance=provenance,
        build_processor=build,
        run_dir=context.run_dir,
        report_progress=context.report_progress,
    )
