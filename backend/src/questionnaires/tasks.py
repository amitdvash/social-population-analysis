from hashlib import sha256

from pydantic import JsonValue

from src.accounts.service import get_llm_key
from src.clients.llm.exceptions import LLMKeyMissingError
from src.clients.llm.registry import get_provider
from src.clients.postgres import SessionLocal
from src.datasets.service import resolve_dataset
from src.jobs.types import JobContext
from src.questionnaires.constants import MAX_POSTS_BYTES, MIN_WORDS, MODULE, PROMPT_VERSION
from src.questionnaires.processor import build_processor, read_prompt
from src.questionnaires.schemas import QuestionnaireRunParams
from src.questionnaires.service import find_model, load_questionnaire, saved_questionnaire
from src.questionnaires.types import Questionnaire
from src.shared.analysis import parse_run_params, run_analysis
from src.shared.result_store import read_run_metadata


def run(context: JobContext) -> None:
    """Answer a questionnaire for every author of a dataset; the handler of its job type."""
    params = parse_run_params(QuestionnaireRunParams, context.params, context.run_dir)
    # Again here, since the list may have changed before a resume.
    model = find_model(params.provider, params.model)
    provider = get_provider(params.provider)
    started = read_run_metadata(context.run_dir)
    questionnaire = (
        load_questionnaire(params.questionnaire_id)
        if started is None
        else saved_questionnaire(started)
    )
    with SessionLocal() as session:
        dataset_dir = resolve_dataset(session, context.project_id, params.dataset_id)
        api_key = (
            get_llm_key(session, context.requested_by, params.provider)
            if provider.needs_api_key
            else None
        )
    if provider.needs_api_key and api_key is None:
        raise LLMKeyMissingError(provider.label)
    run_analysis(
        MODULE,
        params,
        dataset_dir=dataset_dir,
        provenance=_provenance(params, questionnaire, model.model_id),
        build_processor=lambda params: build_processor(params, questionnaire, api_key),
        run_dir=context.run_dir,
        report_progress=context.report_progress,
    )


def _provenance(
    params: QuestionnaireRunParams, questionnaire: Questionnaire, model_id: str
) -> dict[str, JsonValue]:
    """Everything besides the params that affects the answers."""
    provider = get_provider(params.provider)
    prompt = read_prompt("system").template + read_prompt("user").template
    return {
        "prompt_version": PROMPT_VERSION,
        "questionnaire_version": questionnaire.version,
        # The whole definition, so a run is scored and resumed as it started, whatever happens
        # to the file.
        "questionnaire": questionnaire.model_dump(mode="json"),
        # Catches an edit made without a new version.
        "prompt_sha256": sha256(prompt.encode()).hexdigest(),
        "min_words": MIN_WORDS,
        "max_posts_bytes": MAX_POSTS_BYTES,
        "llm_options": provider.options,
        # The same for one model at every provider, unlike the provider's name for it.
        "model_id": model_id,
        "model_revision": provider.model_revision(params.model),
    }
