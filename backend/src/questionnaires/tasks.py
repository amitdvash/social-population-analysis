from hashlib import sha256

from pydantic import JsonValue

from src.clients.llm.registry import get_provider
from src.clients.postgres import SessionLocal
from src.datasets.service import resolve_dataset
from src.jobs.types import JobContext
from src.questionnaires.constants import MAX_POSTS_BYTES, MIN_WORDS, MODULE, PROMPT_VERSION
from src.questionnaires.processor import build_processor, read_prompt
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
        provenance=_provenance(params),
        build_processor=build_processor,
        run_dir=context.run_dir,
        report_progress=context.report_progress,
    )


def _provenance(params: QuestionnaireRunParams) -> dict[str, JsonValue]:
    """Everything besides the params that affects the answers."""
    questionnaire = load_questionnaire(params.questionnaire_id)
    provider = get_provider(params.provider)
    prompt = read_prompt("system").template + read_prompt("user").template
    return {
        "prompt_version": PROMPT_VERSION,
        "questionnaire_version": questionnaire.version,
        # These catch an edit made without a new version.
        "prompt_sha256": sha256(prompt.encode()).hexdigest(),
        "questionnaire_sha256": questionnaire.content_sha256,
        "scoring_sha256": questionnaire.scoring_sha256,
        "min_words": MIN_WORDS,
        "max_posts_bytes": MAX_POSTS_BYTES,
        "llm_options": provider.options,
        "model_revision": provider.model_revision(params.model),
    }
