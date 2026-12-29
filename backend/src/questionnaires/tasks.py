import threading
from hashlib import sha256

from pydantic import JsonValue, SecretStr

from src.accounts.service import get_llm_key
from src.clients.llm.exceptions import LLMKeyMissingError
from src.clients.llm.registry import get_provider
from src.clients.postgres import SessionLocal
from src.datasets.service import resolve_dataset
from src.jobs.types import JobContext, LLMChoice
from src.questionnaires.constants import MAX_POSTS_BYTES, MIN_WORDS, MODULE, PROMPT_VERSION
from src.questionnaires.processor import build_processor, read_prompt
from src.questionnaires.schemas import QuestionnaireRunParams
from src.questionnaires.service import (
    find_run_model,
    load_questionnaire,
    run_model_id,
    saved_provenance,
    saved_questionnaire,
)
from src.questionnaires.types import Questionnaire
from src.shared.analysis import parse_run_params, run_analysis
from src.shared.exceptions import RunConfigChangedError
from src.shared.result_store import read_run_metadata
from src.shared.types import RunMetadata


def run(context: JobContext) -> None:
    """Answer a questionnaire for every author of a dataset; the handler of its job type.

    The attempt may ask another provider than the params, which stay as the run started, but
    only for the same model.
    """
    params = parse_run_params(QuestionnaireRunParams, context.params, context.run_dir)
    started_with = LLMChoice(provider=params.provider, model=params.model)
    llm = context.llm or started_with
    # Again here, since the allowed providers may have changed before a resume.
    model = find_run_model(llm)
    started = read_run_metadata(context.run_dir)
    if run_model_id(started_with, started) != model.model_id:
        raise RunConfigChangedError()
    questionnaire = (
        load_questionnaire(params.questionnaire_id)
        if started is None
        else saved_questionnaire(started)
    )
    with SessionLocal() as session:
        dataset_dir = resolve_dataset(session, context.project_id, params.dataset_id)

    provider = get_provider(llm.provider)
    api_key: SecretStr | None = None
    key_lock = threading.Lock()

    def read_api_key() -> SecretStr | None:
        nonlocal api_key
        # One thread at a time, so a run holds one more database connection and not one for each
        # author in flight: all the workers' runs share the database's limit.
        with key_lock:
            api_key = _read_api_key(context.requested_by, llm.provider)
            return api_key

    # Before anything is loaded or saved, so a run without a key stops at once.
    read_api_key()
    provider_provenance = _provider_provenance(llm, started_with, started)
    options = provider_provenance["llm_options"]
    if started is not None and llm != _llm_of(started, started_with):
        # The saved ones belong to another provider's model, which this attempt does not ask.
        options = provider.request_options(llm.model)
    assert isinstance(options, dict)
    provenance = _provenance(questionnaire, model.model_id) | provider_provenance
    run_analysis(
        MODULE,
        params,
        dataset_dir=dataset_dir,
        provenance=provenance,
        build_processor=lambda params: build_processor(
            params, questionnaire, llm, options, read_api_key
        ),
        run_dir=context.run_dir,
        report_progress=context.report_progress,
        # With the key read last: the user may replace it during the run by one of another plan.
        max_in_flight=lambda: provider.parallel_requests(llm.model, api_key),
    )


def _read_api_key(user_id: int, provider_name: str) -> SecretStr | None:
    """Return the user's key as it is now, or None for a provider that needs none.

    Raises:
        LLMKeyMissingError: the provider needs a key, and the user has none any more.
    """
    provider = get_provider(provider_name)
    if not provider.needs_api_key:
        return None
    with SessionLocal() as session:
        api_key = get_llm_key(session, user_id, provider_name)
    if api_key is None:
        raise LLMKeyMissingError(provider.label)
    return api_key


def _provenance(questionnaire: Questionnaire, model_id: str) -> dict[str, JsonValue]:
    """Everything besides the params and the provider that affects the answers."""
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
        # The same for one model at every provider, unlike the provider's name for it.
        "model_id": model_id,
    }


def _provider_provenance(
    llm: LLMChoice, started_with: LLMChoice, started: RunMetadata | None
) -> dict[str, JsonValue]:
    """The part of the provenance that depends on what the first attempt to save anything asked.

    A run keeps the options it saved, so all its requests to that model are alike even if the
    provider's list, or our code, has changed since.
    """
    provider = get_provider(llm.provider)
    if started is None:
        return {
            "llm": llm.model_dump(),
            "llm_options": provider.request_options(llm.model),
            "model_revision": provider.model_revision(llm.model),
        }
    saved = saved_provenance(started)
    kept: dict[str, JsonValue] = {
        key: saved[key] for key in ("llm", "llm_options", "model_revision") if key in saved
    }
    if llm == _llm_of(started, started_with):
        # Compared with the saved one: a local model's weights may have been replaced.
        kept["model_revision"] = provider.model_revision(llm.model)
    return kept


def _llm_of(started: RunMetadata, started_with: LLMChoice) -> LLMChoice:
    """Return whose options the run saved; runs from before this was saved chose it in params."""
    saved = saved_provenance(started).get("llm")
    return started_with if saved is None else LLMChoice.model_validate(saved)
