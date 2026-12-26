from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path

import pyarrow as pa
from pydantic import JsonValue
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.clients.llm.registry import get_provider
from src.config import settings
from src.datasets.parquet_dao import ParquetDAO
from src.datasets.service import get_dataset
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.constants import JOB_TITLE_SEPARATOR
from src.jobs.models import Job
from src.jobs.types import FinishedRun
from src.projects.types import ProjectAccess
from src.questionnaires.constants import MODULE, AnswerStatus
from src.questionnaires.dao import TraitStatistics, open_results
from src.questionnaires.exceptions import (
    LLMModelNotAllowedError,
    LLMModelUnavailableError,
    QuestionnaireNotFoundError,
)
from src.questionnaires.schemas import (
    AuthorScoresOut,
    AuthorsSummary,
    ItemSummary,
    ModelOut,
    PopulationSummary,
    QuestionnaireOut,
    QuestionnaireRunParams,
    RunSummaryOut,
    TraitSummary,
)
from src.questionnaires.types import Questionnaire
from src.shared.export import ExportFormat, build_xlsx, iter_csv, iter_file
from src.shared.types import RunMetadata

DEFINITIONS_DIR = Path(__file__).parent / "definitions"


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


def list_models() -> list[ModelOut]:
    """Return the models a run may use, and whether each is ready."""
    models = []
    for model in settings.llm_models:
        provider = get_provider(model.provider)
        models.append(
            ModelOut(
                **model.model_dump(),
                sends_posts_out=provider.sends_posts_out,
                unavailable_reason=provider.unavailable_reason(model.model),
            )
        )
    return models


def unready_reason() -> str | None:
    """Why no configured model can answer now, for the questionnaires feature; None if one can.

    The local models download in their own container, so the feature waits for them and
    has no setup step. A model of a provider that needs no server of ours is always ready.
    """
    if not settings.llm_models:
        return "No language model is configured: set LLM_MODELS for the server."
    reasons = []
    for model in settings.llm_models:
        reason = get_provider(model.provider).unavailable_reason(model.model)
        if reason is None:
            return None
        reasons.append(f"{model.label}: {reason}")
    return "No language model can answer yet. " + " ".join(reasons)


def check_model_allowed(provider: str, model: str) -> None:
    """Raise LLMModelNotAllowedError unless the model is on the list."""
    if (provider, model) not in {(item.provider, item.model) for item in settings.llm_models}:
        raise LLMModelNotAllowedError()


def start_run(session: Session, access: ProjectAccess, params: QuestionnaireRunParams) -> Job:
    """Queue a questionnaire run over a dataset of the project.

    Raises:
        LLMModelNotAllowedError: the model is not on the list.
        QuestionnaireNotFoundError: no such questionnaire.
        DatasetNotFoundError: no such dataset in this project.
        LLMModelUnavailableError: the model cannot answer now.
        ActiveJobLimitError: the user already has the most active jobs allowed.
        QueueUnavailableError: Redis could not be reached.
    """
    check_model_allowed(params.provider, params.model)
    questionnaire = load_questionnaire(params.questionnaire_id)
    dataset = get_dataset(session, access.project_id, params.dataset_id)
    reason = get_provider(params.provider).unavailable_reason(params.model)
    if reason is not None:
        raise LLMModelUnavailableError(reason)
    title = f"{questionnaire.title}{JOB_TITLE_SEPARATOR}{dataset.name}"
    return runner.enqueue(session, access, MODULE.name, params, title=title)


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
    return RunSummaryOut(
        job_id=run.job.id,
        params=run.job.params,
        questionnaire=QuestionnaireOut.model_validate(questionnaire),
        # The questionnaire is above, without its scoring key.
        provenance={
            key: value for key, value in _provenance(run.metadata).items() if key != "questionnaire"
        },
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
    table = pa.table(
        {
            "author_id": pa.array([row.author_id for row in rows], pa.string()),
            "population": pa.array([row.population for row in rows], pa.string()),
            "outcome": pa.array([row.outcome for row in rows], pa.string()),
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
            "Scores",
            f"The mean of a trait's answered items, from {min(questionnaire.scale)} to "
            f"{max(questionnaire.scale)}, after reversing the reverse items. Empty when fewer "
            "than half of them were answered.",
        ),
    ]
    return filename, iter_file(build_xlsx(table.schema, [table], table.num_rows, about))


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
    return Questionnaire.model_validate(_provenance(metadata)["questionnaire"])


def _provenance(metadata: RunMetadata) -> dict[str, JsonValue]:
    provenance = metadata.config["provenance"]
    assert isinstance(provenance, dict)
    return provenance
