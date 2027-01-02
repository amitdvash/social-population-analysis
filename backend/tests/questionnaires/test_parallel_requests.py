"""Questionnaire runs that send several requests at once (#238), with a fake provider."""

import threading
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any, override

import pyarrow.parquet as pq
import pytest
from pydantic import JsonValue, SecretStr
from sqlalchemy import update
from sqlalchemy.orm import Session

from src.clients.llm.exceptions import LLMQuotaUsedUpError
from src.clients.llm.registry import PROVIDERS
from src.clients.llm.types import LLMReply
from src.config import LLMModel, settings
from src.datasets.service import upload_dataset
from src.datasets.types import ColumnMapping
from src.jobs import service as jobs_service
from src.jobs import tasks as jobs_tasks
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects.types import ProjectAccess
from src.questionnaires import processor, tasks
from src.questionnaires.constants import MODULE
from tests.datasets.helpers import MAPPING_JSON
from tests.questionnaires.helpers import PARAMS, FakeProvider, as_class, reply, sent_posts

AUTHORS = 6


class ParallelProvider(FakeProvider):
    """Takes several requests at once; ``answer`` gets the number of the author in each."""

    def __init__(self, parallel: int, answer: Callable[[int], str]) -> None:
        super().__init__()
        self.parallel = parallel
        self.answer = answer
        self.most_in_flight = 0
        self._in_flight = 0
        self._lock = threading.Lock()

    @override
    def parallel_requests(self, model: str, api_key: SecretStr | None) -> int:
        return self.parallel

    @override
    def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        options: Mapping[str, JsonValue],
        api_key: SecretStr | None = None,
    ) -> LLMReply:
        call = {"user": user}
        with self._lock:
            self.calls.append(call)
            self._in_flight += 1
            self.most_in_flight = max(self.most_in_flight, self._in_flight)
        try:
            return LLMReply(self.answer(author_in(call)), None)
        finally:
            with self._lock:
                self._in_flight -= 1

    def authors(self) -> list[int]:
        return sorted(author_in(call) for call in self.calls)


def author_in(call: dict[str, str]) -> int:
    [post] = sent_posts(call)
    return int(post.removeprefix("Post of author "))


def reply_for(author: int) -> str:
    return reply(O01=author % 5 + 1)


UseProvider = Callable[[ParallelProvider], None]


@pytest.fixture
def use_provider(monkeypatch: pytest.MonkeyPatch, db_session: Session) -> UseProvider:
    def session() -> Session:
        return Session(
            bind=db_session.connection(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

    monkeypatch.setattr(tasks, "SessionLocal", session)
    monkeypatch.setattr(jobs_tasks, "SessionLocal", session)
    monkeypatch.setattr(processor, "MIN_WORDS", 1)
    model = LLMModel(provider=PARAMS.provider, model=PARAMS.model, label="Test")
    monkeypatch.setattr(settings, "llm_models", [model])

    def use(provider: ParallelProvider) -> None:
        monkeypatch.setitem(PROVIDERS, PARAMS.provider, as_class(provider))

    return use


@pytest.fixture
def new_job(db_session: Session, access: ProjectAccess, data_dir: Path) -> Callable[[], Job]:
    """Create a run over a dataset of ``AUTHORS`` authors with one post each."""
    numbers = range(AUTHORS)
    authors = "author_id,username,mbti\n" + "".join(f"a{n},user{n},INTJ\n" for n in numbers)
    posts = "id,author,body,created_utc,lang,subreddit\n" + "".join(
        f"p{n},a{n},Post of author {n},2021-01-01T10:00:00Z,en,test\n" for n in numbers
    )
    dataset, _ = upload_dataset(
        db_session,
        access,
        "Six authors",
        BytesIO(authors.encode()),
        BytesIO(posts.encode()),
        ColumnMapping.model_validate_json(MAPPING_JSON),
    )
    params = PARAMS.model_copy(update={"dataset_id": dataset.id}).model_dump(mode="json")

    def create() -> Job:
        return jobs_service.create_job(db_session, access, MODULE.name, params, title="A run")

    return create


def saved_parts(job: Job) -> dict[int, list[dict[str, Any]]]:
    """The rows of each saved batch, which is one author, by the batch's number."""
    parts = jobs_service.run_directory(job.id).glob("part-*.parquet")
    return {int(path.stem.removeprefix("part-")): pq.read_table(path).to_pylist() for path in parts}


def test_several_requests_at_once_give_the_results_of_one_at_a_time(
    db_session: Session, new_job: Callable[[], Job], use_provider: UseProvider
) -> None:
    single = ParallelProvider(1, reply_for)
    use_provider(single)
    one_by_one = new_job()
    run_job(one_by_one.id, 1)

    # Passes only if three requests are in flight at the same time.
    together = threading.Barrier(3)

    def answer(author: int) -> str:
        together.wait(timeout=10)
        return reply_for(author)

    several = ParallelProvider(3, answer)
    use_provider(several)
    at_once = new_job()
    run_job(at_once.id, 1)

    assert (single.most_in_flight, several.most_in_flight) == (1, 3)
    assert several.authors() == list(range(AUTHORS))
    assert saved_parts(at_once) == saved_parts(one_by_one)
    assert len(saved_parts(at_once)) == AUTHORS
    db_session.refresh(at_once)
    assert at_once.status == JobStatus.SUCCEEDED
    assert (at_once.progress_done, at_once.progress_total) == (AUTHORS, AUTHORS)


def test_a_used_up_quota_keeps_the_replies_on_their_way_and_a_resume_asks_only_the_rest(
    db_session: Session,
    access: ProjectAccess,
    new_job: Callable[[], Job],
    use_provider: UseProvider,
) -> None:
    together = threading.Barrier(3)

    def answer(author: int) -> str:
        together.wait(timeout=10)
        if author == 1:
            raise LLMQuotaUsedUpError("Fake", datetime(2027, 1, 1, tzinfo=UTC))
        return reply_for(author)

    first = ParallelProvider(3, answer)
    use_provider(first)
    job = new_job()

    run_job(job.id, 1)

    db_session.refresh(job)
    assert (job.status, job.error_code) == (JobStatus.STOPPED, "llm_quota_used_up")
    assert first.authors() == [0, 1, 2]
    assert sorted(saved_parts(job)) == [0, 2]
    assert job.progress_done == 2

    second = ParallelProvider(3, reply_for)
    use_provider(second)
    jobs_service.resume_job(db_session, access, job.id)
    run_job(job.id, 2)

    db_session.refresh(job)
    assert (job.status, job.progress_done) == (JobStatus.SUCCEEDED, AUTHORS)
    assert second.authors() == [1, 3, 4, 5]


RecordDone = Callable[[int, int], None]


@pytest.fixture
def before_progress(monkeypatch: pytest.MonkeyPatch) -> Callable[[RecordDone], None]:
    """Call a function with the job's id and the number of authors done, before each is stored."""
    record_progress = jobs_service.record_progress

    def install(call: RecordDone) -> None:
        def record(
            session: Session, job_id: int, attempt: int, done: int, *args: Any, **kwargs: Any
        ) -> bool:
            call(job_id, done)
            return record_progress(session, job_id, attempt, done, *args, **kwargs)

        monkeypatch.setattr(jobs_service, "record_progress", record)

    return install


def test_a_stop_saves_the_replies_on_their_way_and_a_resume_asks_only_the_rest(
    db_session: Session,
    access: ProjectAccess,
    new_job: Callable[[], Job],
    use_provider: UseProvider,
    before_progress: Callable[[RecordDone], None],
) -> None:
    together = threading.Barrier(3)
    is_stopped = threading.Event()

    def answer(author: int) -> str:
        together.wait(timeout=10)
        if author > 0:
            assert is_stopped.wait(timeout=10)
        return reply_for(author)

    first = ParallelProvider(3, answer)
    use_provider(first)
    job = new_job()

    def stop_after_the_first_author(job_id: int, done: int) -> None:
        if done == 1:
            jobs_service.stop_job(db_session, access, job_id)
            is_stopped.set()

    before_progress(stop_after_the_first_author)

    run_job(job.id, 1)

    db_session.refresh(job)
    assert (job.status, job.error_code, job.heartbeat_at) == (JobStatus.STOPPED, None, None)
    assert first.authors() == [0, 1, 2]
    assert sorted(saved_parts(job)) == [0, 1, 2]
    assert job.progress_done == 3

    second = ParallelProvider(3, reply_for)
    use_provider(second)
    before_progress(lambda *_: None)
    jobs_service.resume_job(db_session, access, job.id)
    run_job(job.id, 2)

    db_session.refresh(job)
    assert (job.status, job.progress_done) == (JobStatus.SUCCEEDED, AUTHORS)
    assert second.authors() == [3, 4, 5]


def test_a_cancelled_run_sends_and_saves_nothing_more_and_frees_its_worker(
    db_session: Session,
    access: ProjectAccess,
    new_job: Callable[[], Job],
    use_provider: UseProvider,
    before_progress: Callable[[RecordDone], None],
) -> None:
    together = threading.Barrier(3)
    test_is_over = threading.Event()

    def answer(author: int) -> str:
        together.wait(timeout=10)
        if author > 0:
            test_is_over.wait(timeout=10)
        return reply_for(author)

    provider = ParallelProvider(3, answer)
    use_provider(provider)
    job = new_job()

    def cancel_after_the_first_author(job_id: int, done: int) -> None:
        if done == 1:
            jobs_service.cancel_job(db_session, access, job_id)

    before_progress(cancel_after_the_first_author)
    try:
        run_job(job.id, 1)
        # Read while the other two requests cannot end yet.
        db_session.refresh(job)
        # No heartbeat: the worker writes nothing more, and takes its next job.
        assert (job.status, job.heartbeat_at) == (JobStatus.CANCELLED, None)
        assert provider.authors() == [0, 1, 2]
        assert sorted(saved_parts(job)) == [0]
    finally:
        test_is_over.set()


@pytest.mark.parametrize("doubt", ["a newer attempt", "no heartbeat"])
def test_a_worker_that_may_have_lost_a_stopped_run_abandons_the_rest(
    db_session: Session,
    access: ProjectAccess,
    new_job: Callable[[], Job],
    use_provider: UseProvider,
    before_progress: Callable[[RecordDone], None],
    monkeypatch: pytest.MonkeyPatch,
    doubt: str,
) -> None:
    together = threading.Barrier(3)
    is_stopped = threading.Event()
    test_is_over = threading.Event()

    def answer(author: int) -> str:
        together.wait(timeout=10)
        if author == 1:
            assert is_stopped.wait(timeout=10)
        if author == 2:
            test_is_over.wait(timeout=10)
        return reply_for(author)

    use_provider(ParallelProvider(3, answer))
    job = new_job()

    def lose_the_run_during_the_stop(job_id: int, done: int) -> None:
        if done == 1:
            jobs_service.stop_job(db_session, access, job_id)
            if doubt == "no heartbeat":
                # The next report finds that the last heartbeat is too old.
                monkeypatch.setattr(jobs_tasks, "STOP_WITHOUT_HEARTBEAT_AFTER", timedelta(0))
            is_stopped.set()
        elif done == 2:
            db_session.execute(
                update(Job).where(Job.id == job_id).values(status=JobStatus.QUEUED, attempt=2)
            )
            db_session.commit()

    before_progress(lose_the_run_during_the_stop)
    try:
        run_job(job.id, 1)
        assert sorted(saved_parts(job)) == [0, 1]
    finally:
        test_is_over.set()

    db_session.refresh(job)
    expected = (JobStatus.QUEUED, 2) if doubt == "a newer attempt" else (JobStatus.STOPPED, 1)
    assert (job.status, job.attempt, job.progress_done) == (*expected, 1)
