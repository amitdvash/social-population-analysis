from datetime import timedelta
from importlib.metadata import version

from pydantic import JsonValue

from src.clients.postgres import SessionLocal
from src.config import settings
from src.datasets.service import resolve_dataset
from src.emotions.constants import (
    EMOTIONS_MODEL,
    MODULE,
    ONNX_FILE,
    SENTIMENT_MODEL,
    SETUP_JOB_TYPE,
)
from src.emotions.model_download import download_models
from src.emotions.processor import build_processor
from src.emotions.schemas import EmotionsRunParams
from src.features import service as features_service
from src.jobs.constants import JOB_TYPES
from src.jobs.types import JobContext, SystemJobContext
from src.shared.analysis import parse_run_params, run_analysis
from src.shared.text import PREPROCESSING_VERSION


def run(context: JobContext) -> None:
    """Score a dataset's posts with the sentiment and the emotions model, as a job."""
    params = parse_run_params(EmotionsRunParams, context.params, context.run_dir)
    with SessionLocal() as session:
        dataset_dir = resolve_dataset(session, context.project_id, params.dataset_id)
    run_analysis(
        MODULE,
        params,
        dataset_dir=dataset_dir,
        provenance=_provenance(),
        build_processor=build_processor,
        run_dir=context.run_dir,
        report_progress=context.report_progress,
    )


def set_up(context: SystemJobContext) -> None:
    """Download and verify the models, then mark the emotions feature ready, as a job."""
    timeout = timedelta(seconds=JOB_TYPES[SETUP_JOB_TYPE].timeout_seconds)
    download_models(settings.models_dir, context.report_progress, leftover_after=timeout)
    with SessionLocal() as session:
        features_service.record_setup_done(session, MODULE.name)


def _provenance() -> dict[str, JsonValue]:
    """Everything that affects the scores, ADR 0006 decision 9; the libraries are as installed."""
    return {
        "models": {model.repository: model.revision for model in (SENTIMENT_MODEL, EMOTIONS_MODEL)},
        "runtime": "onnxruntime-cpu",
        "weights": ONNX_FILE,
        "precision": "fp32",
        "libraries": {name: version(name) for name in ("onnxruntime", "tokenizers")},
        "max_length": {
            "sentiment": SENTIMENT_MODEL.max_length,
            "emotions": EMOTIONS_MODEL.max_length,
        },
        "preprocessing": PREPROCESSING_VERSION,
    }
