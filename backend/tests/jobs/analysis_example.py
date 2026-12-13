"""A test-only analysis module, written the way ADR 0005's example module is.

Scores each post by the length of its text. The ``example_module`` fixture of
``test_analysis_run.py`` registers ``run`` in JOB_TYPES by import path, as a real
module's line would be.
"""

import pyarrow as pa
import pyarrow.compute as pc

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


def run(context: JobContext) -> None:
    params = parse_run_params(ExampleRunParams, context.params, context.run_dir)
    with SessionLocal() as session:
        dataset_dir = resolve_dataset(session, context.project_id, params.dataset_id)
    run_analysis(
        MODULE,
        params,
        dataset_dir=dataset_dir,
        provenance={},
        build_processor=build_processor,
        run_dir=context.run_dir,
        report_progress=context.report_progress,
    )
