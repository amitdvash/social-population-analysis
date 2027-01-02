from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Literal

import pyarrow as pa
from pydantic import JsonValue
from sqlalchemy.orm import Session

from src.accounts import service as accounts_service
from src.accounts.exceptions import UnreadableLlmKeyError
from src.accounts.models import User
from src.clients.llm.exceptions import (
    LLMKeyMissingError,
    LLMModelUnavailableError,
    LLMRequestError,
)
from src.clients.llm.registry import (
    available_models,
    describe_model,
    get_provider,
    is_allowed_outside,
    model_id_of,
    provider_label,
)
from src.clients.llm.types import (
    BYTES_PER_TOKEN,
    ModelAbilities,
    OfferedModel,
    ReasoningLevel,
)
from src.datasets.parquet_dao import ParquetDAO
from src.datasets.service import get_dataset
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.constants import JOB_TITLE_SEPARATOR
from src.jobs.models import Job
from src.jobs.types import FinishedRun, LLMChoice, ResumeOption
from src.projects.types import ProjectAccess
from src.questionnaires.constants import MODULE, AnswerStatus
from src.questionnaires.dao import TraitStatistics, open_results
from src.questionnaires.exceptions import (
    LLMModelNotAllowedError,
    LLMSettingNotSupportedError,
    QuestionnaireNotFoundError,
)
from src.questionnaires.processor import build_system_prompt, build_user_prompt
from src.questionnaires.schemas import (
    DEFAULT_MIN_WORDS,
    TEXT_LIMITS,
    AuthorScoresOut,
    AuthorsSummary,
    ItemSummary,
    ModelOut,
    PopulationSummary,
    QuestionnaireOut,
    QuestionnaireRunParams,
    ReasoningLevelOut,
    RunSummaryOut,
    TextSize,
    TraitSummary,
)
from src.questionnaires.types import Questionnaire
from src.shared.export import ExportFormat, build_xlsx, iter_csv, iter_file
from src.shared.result_store import read_run_metadata
from src.shared.types import RunMetadata

DEFINITIONS_DIR = Path(__file__).parent / "definitions"
# Of Hebrew, at about one token a letter. Fewer than BYTES_PER_TOKEN: a model is offered long text
# only if it surely fits, because a prompt that does not fit may stop the run.
FEWEST_BYTES_PER_TOKEN = 2


def load_questionnaire(questionnaire_id: str) -> Questionnaire:
    """Return the questionnaire with this id.

    Raises:
        QuestionnaireNotFoundError: no definition has this id.
    """
    path = DEFINITIONS_DIR / f"{questionnaire_id}.json"
    if not path.is_file():
        raise QuestionnaireNotFoundError()
    return Questionnaire.model_validate_json(path.read_bytes())


def list_questionnaires() -> list[Questionnaire]:
    """Return every questionnaire, by id."""
    return [load_questionnaire(path.stem) for path in sorted(DEFINITIONS_DIR.glob("*.json"))]


def list_models(session: Session, user: User) -> list[ModelOut]:
    """Return the models this user can choose, whether each is ready, and what a run may set on it.

    First the ones that are on for everyone, then the ones the user turned on.
    """
    models = _describe_for_user(
        session, user, accounts_service.list_chosen_llm_models(session, user)
    )
    # Nothing to save: this gives the connection back before the wait for the providers.
    session.commit()
    return [
        # The form cannot choose a model without a key, so its provider is not asked.
        model if model.unavailable_code == "missing_key" else _with_settings(model)
        for model in models
    ]


def _with_settings(model: ModelOut) -> ModelOut:
    """Add what a run may set; without an answer from the provider, only the defaults."""
    try:
        abilities = get_provider(model.provider).abilities(model.model)
    except LLMRequestError:
        return model
    return model.model_copy(
        update={
            "reasoning_levels": [
                ReasoningLevelOut(level=level, max_reply_tokens=tokens)
                for level, tokens in abilities.reasoning.items()
            ],
            "text_sizes": _text_sizes(abilities),
        }
    )


def _text_sizes(abilities: ModelAbilities) -> list[TextSize]:
    """Return the sizes that fit in the model with any reasoning level it offers."""
    longest = _longest_prompt_bytes(TextSize.LONG) // FEWEST_BYTES_PER_TOKEN
    if (abilities.max_prompt_tokens or 0) < longest:
        return [TextSize.STANDARD]
    return [TextSize.STANDARD, TextSize.LONG]


def require_supported_settings(
    llm: LLMChoice, reasoning: ReasoningLevel | None, text: TextSize | None
) -> None:
    """Check that the provider can run the model with these settings of a run.

    The defaults always can, so they ask the provider nothing.

    Raises:
        LLMSettingNotSupportedError: it cannot.
        LLMRequestError: the provider did not say, or no longer offers the model.
    """
    if reasoning is None and text is not TextSize.LONG:
        return
    provider = get_provider(llm.provider)
    abilities = provider.abilities(llm.model)
    if reasoning is not None and reasoning not in abilities.reasoning:
        raise LLMSettingNotSupportedError(
            f"{provider.label} does not offer {reasoning} reasoning for this model. Choose "
            "another reasoning level or another model."
        )
    if text is TextSize.LONG and text not in _text_sizes(abilities):
        raise LLMSettingNotSupportedError(
            f"This model does not have room for long text at {provider.label}. Choose standard "
            "text or another model."
        )


def _describe_for_user(
    session: Session, user: User, offered: list[tuple[str, OfferedModel]]
) -> list[ModelOut]:
    key_problems = {name: _key_problem(session, user, name) for name, _ in offered}
    models = []
    for name, model in offered:
        provider = get_provider(name)
        code: Literal["missing_key", "not_ready"] | None
        reason = key_problems[name]
        if reason is not None:
            code = "missing_key"
        else:
            reason = provider.unavailable_reason(model.model)
            code = None if reason is None else "not_ready"
        free_plan = model.free_plan
        models.append(
            ModelOut(
                provider=name,
                provider_label=provider.label,
                model=model.model,
                model_id=model.model_id,
                label=model.label,
                price=model.price,
                free_requests_per_day=free_plan.requests_per_day if free_plan else None,
                free_tokens_per_day=free_plan.tokens_per_day if free_plan else None,
                sends_posts_out=provider.sends_posts_out,
                is_tested=model.is_tested,
                unavailable_code=code,
                unavailable_reason=reason,
            )
        )
    return models


def longest_prompt_tokens() -> int:
    """Return about how many tokens the longest prompt of any questionnaire takes.

    The questionnaires feature names it, as its ``longest_prompt``. It is for the standard text,
    which is all a model needs room for.
    """
    return _longest_prompt_bytes(TextSize.STANDARD) // BYTES_PER_TOKEN


def _longest_prompt_bytes(text: TextSize) -> int:
    longest = max(
        len(build_system_prompt(item).encode()) + len(build_user_prompt([], item).encode())
        for item in list_questionnaires()
    )
    return longest + TEXT_LIMITS[text].max_posts_bytes


def _key_problem(session: Session, user: User, provider_name: str) -> str | None:
    """Return why the user has no key the provider can use, in words, or None if it needs none.

    A saved key that no longer decrypts counts as missing: the user must enter it again.
    """
    provider = get_provider(provider_name)
    if not provider.needs_api_key:
        return None
    try:
        api_key = accounts_service.get_llm_key(session, user.id, provider_name)
    except UnreadableLlmKeyError as exc:
        return exc.message
    return LLMKeyMissingError(provider.label).message if api_key is None else None


def list_resume_options(
    session: Session, user: User, job: Job, current: LLMChoice | None
) -> list[ResumeOption]:
    """Return the models that ask what the run asked, as its job type's resume options.

    They are the ones this user can choose, and the run's own: whoever resumes it need not have
    turned on its model, and whoever did may have turned it off since. Of other providers, only
    those that support the run's reasoning level and text size.

    Args:
        current: What the last attempt asked; None if it recorded nothing and asked what the
            run started with.
    """
    started = LLMChoice(provider=job.params["provider"], model=job.params["model"])
    current = current or started
    metadata = read_run_metadata(jobs_service.run_directory(job.id))
    offered_models = _describe_for_user(
        session, user, accounts_service.list_chosen_llm_models(session, user)
    )
    listed = {(item.provider, item.model) for item in offered_models}
    own = [
        (llm.provider, model)
        for llm in dict.fromkeys((started, current))
        if (llm.provider, llm.model) not in listed
        and (model := _find_allowed_model(llm, job.params.get("model_label"))) is not None
    ]
    return [
        ResumeOption(
            **offered.model_dump(include=set(ResumeOption.model_fields)),
            needs_own_key=get_provider(offered.provider).needs_api_key,
            is_current=(offered.provider, offered.model) == (current.provider, current.model),
        )
        for offered in offered_models + _describe_for_user(session, user, own)
        if is_run_model(
            LLMChoice(provider=offered.provider, model=offered.model),
            offered.model_id,
            started,
            metadata,
        )
        and _can_resume_on(
            LLMChoice(provider=offered.provider, model=offered.model), job, started, metadata
        )
    ]


def _can_resume_on(
    llm: LLMChoice, job: Job, started: LLMChoice, metadata: RunMetadata | None
) -> bool:
    """Whether an attempt may ask ``llm`` with the run's own settings.

    What the run saved its options for always may: it sends those again, whatever the provider's
    list says now.
    """
    if llm == (started if metadata is None else saved_llm(metadata, started)):
        return True
    reasoning, text = job.params.get("reasoning"), job.params.get("text_per_author")
    try:
        require_supported_settings(
            llm,
            None if reasoning is None else ReasoningLevel(reasoning),
            None if text is None else TextSize(text),
        )
    except (LLMSettingNotSupportedError, LLMRequestError):
        return False
    return True


def run_model_id(started: LLMChoice, metadata: RunMetadata | None) -> str:
    """Return the ``model_id`` a run keeps on every attempt.

    Args:
        started: What the run's params chose, whose id counts until the run has metadata.
        metadata: What the run saved when it started, so the id stays if the code changes.
    """
    saved = None if metadata is None else saved_provenance(metadata).get("model_id")
    if isinstance(saved, str):
        return saved
    return model_id_of(started.provider, started.model)


def is_run_model(
    llm: LLMChoice, model_id: str, started: LLMChoice, metadata: RunMetadata | None
) -> bool:
    """Return whether an attempt that asks ``llm`` asks the same model as the run's others.

    The run's own provider and model always do: the ``model_id`` we give them changes when they
    join or leave the models that are on for everyone.

    Args:
        model_id: The one ``llm`` has now.
        started: What the run's params chose.
        metadata: What the run saved when it started, if it did.
    """
    own = (started,) if metadata is None else (started, saved_llm(metadata, started))
    return llm in own or model_id == run_model_id(started, metadata)


def saved_llm(metadata: RunMetadata, started: LLMChoice) -> LLMChoice:
    """Return whose options the run saved; runs from before this was saved chose it in params."""
    saved = saved_provenance(metadata).get("llm")
    return started if saved is None else LLMChoice.model_validate(saved)


def unready_reason() -> str | None:
    """Why no offered model can answer now, for the questionnaires feature; None if one can.

    The local models download in their own container, so the feature waits for them and
    has no setup step. A model of an outside provider is always ready here: whether one user
    saved a key for it does not change the feature.
    """
    models = available_models()
    if not models:
        return "No language model is configured: set LLM_MODELS or LLM_PROVIDERS for the server."
    reasons = []
    for name, model in models:
        reason = get_provider(name).unavailable_reason(model.model)
        if reason is None:
            return None
        reasons.append(f"{model.label}: {reason}")
    return "No language model can answer yet. " + " ".join(reasons)


def find_run_model(llm: LLMChoice) -> OfferedModel:
    """Return the model a queued run asks, or raise LLMModelNotAllowedError if it no longer may.

    A provider that is still allowed is enough: the model was on its user's list when they chose
    it, and removing it from there does not stop their runs.
    """
    model = _find_allowed_model(llm)
    if model is None:
        raise LLMModelNotAllowedError()
    return model


def _find_allowed_model(llm: LLMChoice, label: str | None = None) -> OfferedModel | None:
    """Return the model if the installation still allows it, whatever users turned on or off."""
    for name, offered in available_models():
        if (name, offered.model) == (llm.provider, llm.model):
            return offered
    return (
        describe_model(llm.provider, llm.model, label) if is_allowed_outside(llm.provider) else None
    )


def start_run(session: Session, access: ProjectAccess, params: QuestionnaireRunParams) -> Job:
    """Queue a questionnaire run over a dataset of the project.

    Raises:
        LLMModelNotAllowedError: the model is not on this user's list.
        QuestionnaireNotFoundError: no such questionnaire.
        DatasetNotFoundError: no such dataset in this project.
        LLMKeyMissingError: the model needs the user's own API key, and they saved none.
        UnreadableLlmKeyError: their saved key does not decrypt.
        LLMModelUnavailableError: the model cannot answer now.
        LLMSettingNotSupportedError: the model does not offer the reasoning level or text size.
        LLMRequestError: its provider did not say whether it does.
        ActiveJobLimitError: the user already has the most active jobs allowed.
        QueueUnavailableError: Redis could not be reached.
    """
    if params.min_words is None:
        params = params.model_copy(update={"min_words": DEFAULT_MIN_WORDS})
    choices = accounts_service.list_chosen_llm_models(session, access.user)
    model = next(
        (item for name, item in choices if (name, item.model) == (params.provider, params.model)),
        None,
    )
    if model is None:
        raise LLMModelNotAllowedError()
    params = params.model_copy(update={"model_label": model.label})
    provider = get_provider(params.provider)
    questionnaire = load_questionnaire(params.questionnaire_id)
    dataset = get_dataset(session, access.project_id, params.dataset_id)
    if (
        provider.needs_api_key
        and accounts_service.get_llm_key(session, access.user.id, params.provider) is None
    ):
        raise LLMKeyMissingError(provider.label)
    reason = provider.unavailable_reason(params.model)
    if reason is not None:
        raise LLMModelUnavailableError(reason)
    llm = LLMChoice(provider=params.provider, model=params.model)
    require_supported_settings(llm, params.reasoning, params.text_per_author)
    title = f"{questionnaire.title}{JOB_TITLE_SEPARATOR}{dataset.name}"
    return runner.enqueue(session, access, MODULE.name, params, title=title, llm=llm)


def list_runs(
    session: Session, project_id: int, page: int, page_size: int
) -> tuple[list[tuple[Job, User]], int]:
    """Return one page of the project's questionnaire runs, newest first, and the total."""
    return jobs_service.list_jobs(session, project_id, None, page, page_size, job_type=MODULE.name)


def summarize_run(session: Session, project_id: int, job_id: int) -> RunSummaryOut:
    """Return a succeeded run's scores over all its authors and per population.

    Raises:
        JobNotFoundError: no such questionnaire run in this project.
        JobNotSucceededError: the run has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
    """
    run = _find_run(session, project_id, job_id)
    questionnaire = saved_questionnaire(run.metadata)
    populations = ParquetDAO(run.dataset_dir).read_populations()
    with open_results(run.run_dir, questionnaire, populations) as results:
        population_answers = results.count_answers_by_population()
        everyone = _summarize_authors(
            questionnaire,
            results.count_authors_by_outcome(),
            results.summarize_traits(),
            sum(population_answers.values(), Counter()),
        )
        population_outcomes = results.count_outcomes_by_population()
        population_traits = results.summarize_traits_by_population()
        models_reported = results.list_reported_models()
        providers = _provider_labels(results.list_providers())
    return RunSummaryOut(
        job_id=run.job.id,
        params=run.job.params,
        questionnaire=QuestionnaireOut.model_validate(questionnaire),
        # The questionnaire is above, without its scoring key.
        provenance={
            key: value
            for key, value in saved_provenance(run.metadata).items()
            if key != "questionnaire"
        },
        providers=providers,
        models_reported=models_reported,
        **dict(everyone),
        populations=[
            PopulationSummary(
                name=name,
                **dict(
                    _summarize_authors(
                        questionnaire,
                        by_outcome,
                        population_traits[name],
                        population_answers[name],
                    )
                ),
            )
            for name, by_outcome in population_outcomes.items()
        ]
        if populations
        else [],
    )


def list_author_scores(
    session: Session, project_id: int, job_id: int, page: int, page_size: int
) -> tuple[list[AuthorScoresOut], int]:
    """Return one page of a succeeded run's authors with their scores, by id, and the total.

    Raises the same errors as ``summarize_run``.
    """
    run = _find_run(session, project_id, job_id)
    questionnaire = saved_questionnaire(run.metadata)
    populations = ParquetDAO(run.dataset_dir).read_populations()
    with open_results(run.run_dir, questionnaire, populations) as results:
        rows = results.list_authors(page_size, (page - 1) * page_size)
        total = sum(results.count_authors_by_outcome().values())
    authors = [
        AuthorScoresOut.model_validate(
            {
                **row._asdict(),
                "scores": {trait: row.scores[trait] for trait in questionnaire.traits},
            }
        )
        for row in rows
    ]
    return authors, total


def export_scores(
    session: Session, project_id: int, job_id: int, export_format: ExportFormat
) -> tuple[str, Iterator[bytes]]:
    """Return the file name and the content of a run's scores, one row per author by id.

    Raises the same errors as ``summarize_run``, and NotExportableToExcelError when the
    authors do not fit in an Excel workbook.
    """
    run = _find_run(session, project_id, job_id)
    questionnaire = saved_questionnaire(run.metadata)
    # The request's session closes only after the whole response is sent (see
    # jobs_service.export_results).
    session.commit()
    populations = ParquetDAO(run.dataset_dir).read_populations()
    with open_results(run.run_dir, questionnaire, populations) as results:
        rows = results.list_authors()
        providers = _provider_labels(results.list_providers())
    table = pa.table(
        {
            "author_id": pa.array([row.author_id for row in rows], pa.string()),
            "population": pa.array([row.population for row in rows], pa.string()),
            "outcome": pa.array([row.outcome for row in rows], pa.string()),
            "provider": pa.array(
                [None if row.provider is None else provider_label(row.provider) for row in rows],
                pa.string(),
            ),
            **{
                trait: pa.array([row.scores[trait] for row in rows], pa.float64())
                for trait in questionnaire.traits
            },
        }
    )
    filename = f"job-{run.job.id}-{MODULE.name}-scores.{export_format}"
    if export_format is ExportFormat.CSV:
        return filename, iter_csv(table.schema, [table])
    about = [
        *jobs_service.describe_run(run),
        ("Questionnaire", questionnaire.title),
        (
            "Providers",
            f"{', '.join(providers) or 'Not recorded'}. The provider column says which one was "
            "asked about each author; it is empty for an author whose posts were not sent.",
        ),
        (
            "Scores",
            f"The mean of a trait's answered items, from {min(questionnaire.scale)} to "
            f"{max(questionnaire.scale)}, after reversing the reverse items. Empty when fewer "
            "than half of them were answered.",
        ),
    ]
    return filename, iter_file(build_xlsx(table.schema, [table], table.num_rows, about))


def _provider_labels(names: list[str]) -> list[str]:
    return sorted(provider_label(name) for name in names)


def _summarize_authors(
    questionnaire: Questionnaire,
    by_outcome: Mapping[str, int],
    traits: Mapping[str, TraitStatistics],
    answers: Counter[tuple[str, str]],
) -> AuthorsSummary:
    answer_keys = [
        *(str(score) for score in sorted(questionnaire.scale)),
        *(status.value for status in AnswerStatus if status is not AnswerStatus.ANSWERED),
    ]
    return AuthorsSummary(
        authors_total=sum(by_outcome.values()),
        authors_by_outcome={
            "scored": by_outcome.get("scored", 0),
            "insufficient_evidence": by_outcome.get("insufficient_evidence", 0),
            "not_enough_data": by_outcome.get("not_enough_data", 0),
            "invalid_response": by_outcome.get("invalid_response", 0),
            "posts_too_long": by_outcome.get("posts_too_long", 0),
            "timed_out": by_outcome.get("timed_out", 0),
            "posts_refused": by_outcome.get("posts_refused", 0),
        },
        traits=[TraitSummary(name=name, **traits[name]._asdict()) for name in questionnaire.traits],
        items=[
            ItemSummary(
                item_id=item.item_id,
                text=item.text,
                counts={key: answers[item.item_id, key] for key in answer_keys},
            )
            for item in questionnaire.items
        ],
    )


def _find_run(session: Session, project_id: int, job_id: int) -> FinishedRun:
    return jobs_service.find_finished_run(session, project_id, job_id, MODULE.name)


def saved_questionnaire(metadata: RunMetadata) -> Questionnaire:
    """Return the questionnaire as it was when the run started."""
    return Questionnaire.model_validate(saved_provenance(metadata)["questionnaire"])


def saved_provenance(metadata: RunMetadata) -> dict[str, JsonValue]:
    """Return what besides the params the run's answers depend on, as saved when it started."""
    provenance = metadata.config["provenance"]
    assert isinstance(provenance, dict)
    return provenance
