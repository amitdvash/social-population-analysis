from src.clients.llm.registry import get_provider
from src.clients.postgres import SessionLocal
from src.datasets.service import resolve_dataset
from src.jobs.types import JobContext
from src.questionnaires.constants import MODULE, PROMPT_VERSION
from src.questionnaires.processor import build_processor
from src.questionnaires.schemas import QuestionnaireRunParams
from src.questionnaires.service import load_questionnaire
from src.shared.analysis import parse_run_params, run_analysis


def run(context: JobContext) -> None:
    """Answer a questionnaire for every author of a dataset; the handler of its job type."""
    params = parse_run_params(QuestionnaireRunParams, context.params, context.run_dir)
    with SessionLocal() as session:
        dataset_dir = resolve_dataset(session, context.project_id, params.dataset_id)
    run_analysis(
        MODULE,
        params,
        dataset_dir=dataset_dir,
        provenance={
            "prompt_version": PROMPT_VERSION,
            "questionnaire_version": load_questionnaire(params.questionnaire_id).version,
            "model_revision": get_provider(params.provider).model_revision(params.model),
        },
        build_processor=build_processor,
        run_dir=context.run_dir,
        report_progress=context.report_progress,
    )
