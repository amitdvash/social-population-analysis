from pathlib import Path

from pydantic import JsonValue
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.clients.llm.registry import PROVIDERS
from src.config import settings
from src.datasets.service import resolve_dataset
from src.jobs import runner
from src.jobs import service as jobs_service
from src.jobs.constants import JobStatus
from src.jobs.exceptions import JobNotFoundError
from src.jobs.models import Job
from src.projects.types import ProjectAccess
from src.questionnaires.constants import MODULE, AnswerStatus
from src.questionnaires.dao import open_results
from src.questionnaires.exceptions import (
    LLMModelNotAllowedError,
    QuestionnaireNotFoundError,
    QuestionnaireVersionChangedError,
    ResultsNotReadyError,
)
from src.questionnaires.schemas import (
    AuthorScoresOut,
    ItemSummary,
    ModelOut,
    QuestionnaireRunParams,
    RunSummaryOut,
    TraitSummary,
)
from src.questionnaires.types import Questionnaire
from src.shared.result_store import read_run_metadata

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
    """Return the models a run may use."""
    return [
        ModelOut(**model.model_dump(), sends_posts_out=PROVIDERS[model.provider].sends_posts_out)
        for model in settings.llm_models
    ]


def start_run(session: Session, access: ProjectAccess, params: QuestionnaireRunParams) -> Job:
    """Queue a questionnaire run over a dataset of the project.

    Raises:
        LLMModelNotAllowedError: the model is not on the list.
        QuestionnaireNotFoundError: no such questionnaire.
        DatasetNotFoundError: no such dataset in this project.
        ActiveJobLimitError: the user already has the most active jobs allowed.
        QueueUnavailableError: Redis could not be reached.
    """
    allowed = {(model.provider, model.model) for model in settings.llm_models}
    if (params.provider, params.model) not in allowed:
        raise LLMModelNotAllowedError()
    load_questionnaire(params.questionnaire_id)
    resolve_dataset(session, access.project_id, params.dataset_id)
    return runner.enqueue(session, access, MODULE.name, params)


def list_runs(
    session: Session, project_id: int, page: int, page_size: int
) -> tuple[list[tuple[Job, User]], int]:
    """Return one page of the project's questionnaire runs, newest first, and the total."""
    return jobs_service.list_jobs(session, project_id, None, page, page_size, job_type=MODULE.name)


def summarize_run(session: Session, project_id: int, job_id: int) -> RunSummaryOut:
    """Return a succeeded run's scores over all its authors.

    Raises:
        JobNotFoundError: no such questionnaire run in this project.
        ResultsNotReadyError: the run has not succeeded.
        QuestionnaireVersionChangedError: the run used another version of the questionnaire.
    """
    job = _get_succeeded_run(session, project_id, job_id)
    questionnaire, provenance = _load_scoring_key(job)
    with open_results(jobs_service.get_run_dir(job.id), questionnaire) as results:
        by_outcome = results.count_authors_by_outcome()
        traits = results.summarize_traits()
        answers = results.count_answers()
    answer_keys = [
        *(str(score) for score in sorted(questionnaire.scale)),
        *(status.value for status in AnswerStatus if status is not AnswerStatus.ANSWERED),
    ]
    return RunSummaryOut(
        job_id=job.id,
        params=job.params,
        provenance=provenance,
        authors_total=sum(by_outcome.values()),
        authors_by_outcome={
            "scored": by_outcome.get("scored", 0),
            "not_enough_data": by_outcome.get("not_enough_data", 0),
            "invalid_response": by_outcome.get("invalid_response", 0),
        },
        traits=[TraitSummary(name=name, **traits[name]._asdict()) for name in questionnaire.traits],
        items=[
            ItemSummary(
                item_id=item.item_id,
                text=item.text,
                counts={key: answers.get((item.item_id, key), 0) for key in answer_keys},
            )
            for item in questionnaire.items
        ],
    )


def list_author_scores(
    session: Session, project_id: int, job_id: int, page: int, page_size: int
) -> tuple[list[AuthorScoresOut], int]:
    """Return one page of a succeeded run's authors with their scores, by id, and the total.

    Raises the same errors as ``summarize_run``.
    """
    job = _get_succeeded_run(session, project_id, job_id)
    questionnaire, _ = _load_scoring_key(job)
    with open_results(jobs_service.get_run_dir(job.id), questionnaire) as results:
        rows = results.list_authors(page, page_size)
        total = sum(results.count_authors_by_outcome().values())
    authors = [
        AuthorScoresOut.model_validate(
            {
                "author_id": author_id,
                "outcome": outcome,
                "scores": {trait: scores[trait] for trait in questionnaire.traits},
            }
        )
        for author_id, outcome, scores in rows
    ]
    return authors, total


def _get_succeeded_run(session: Session, project_id: int, job_id: int) -> Job:
    job, _ = jobs_service.get_job(session, project_id, job_id)
    if job.type != MODULE.name:
        raise JobNotFoundError()
    if job.status != JobStatus.SUCCEEDED:
        raise ResultsNotReadyError()
    return job


def _load_scoring_key(job: Job) -> tuple[Questionnaire, dict[str, JsonValue]]:
    """Return the questionnaire the run used and the run's provenance."""
    metadata = read_run_metadata(jobs_service.get_run_dir(job.id))
    assert metadata is not None  # A succeeded run wrote it before its first batch.
    provenance = metadata.config["provenance"]
    assert isinstance(provenance, dict)
    questionnaire = load_questionnaire(job.params["questionnaire_id"])
    if questionnaire.version != provenance["questionnaire_version"]:
        raise QuestionnaireVersionChangedError()
    return questionnaire, provenance
