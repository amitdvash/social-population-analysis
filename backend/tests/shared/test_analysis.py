import json
from dataclasses import FrozenInstanceError, replace
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest
from pydantic import Field, JsonValue, ValidationError

from src.datasets.ingestion import build_dataset
from src.datasets.mapping_loader import load_mapping
from src.datasets.parquet_dao import ParquetDAO
from src.jobs.exceptions import JobSupersededError
from src.shared.analysis import (
    AnalysisModule,
    AnalysisParams,
    PopulationChoice,
    choose_authors,
    parse_run_params,
    run_analysis,
    with_sample_seed,
)
from src.shared.exceptions import PopulationWithoutAuthorsError, RunConfigChangedError
from src.shared.pipeline import Processor
from src.shared.post_selection import (
    DateRange,
    Languages,
    PostFilter,
    PostFilterBase,
    PostSelection,
)
from src.shared.result_store import RunMetadataMismatchError
from src.shared.types import (
    Batch,
    BatchResult,
    PopulationCount,
    RunMetadata,
    RunSummary,
    SelectionCount,
)
from tests.datasets.helpers import ENGLISH, IN_2021, build_dated_dataset

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "datasets"

AUTHOR_ID = pa.field("author_id", pa.string(), nullable=False)
POST_ID = pa.field("post_id", pa.string(), nullable=False)
SCORE = pa.field("score", pa.float32())


class ThresholdParams(AnalysisParams):
    threshold: float = 0.5


POST_MODULE = AnalysisModule(
    name="example",
    version="1",
    params_model=ThresholdParams,
    batch_unit="POST",
    batch_size=100,
    result_schema=pa.schema([POST_ID, AUTHOR_ID, SCORE]),
)


def test_processor_id_is_name_at_version() -> None:
    assert POST_MODULE.processor_id == "example@1"


def test_module_is_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        POST_MODULE.version = "2"  # type: ignore[misc]


@pytest.mark.parametrize("schema", [[AUTHOR_ID, SCORE], [AUTHOR_ID, POST_ID, SCORE]])
def test_author_module_may_omit_post_id(schema: list[pa.Field]) -> None:
    module = replace(
        POST_MODULE, batch_unit="AUTHOR", authors_per_batch=10, result_schema=pa.schema(schema)
    )

    assert module.authors_per_batch == 10


@pytest.mark.parametrize(
    "change",
    [
        {"batch_unit": "USER"},
        {"batch_size": 0},
        {"batch_size": -1},
        {"authors_per_batch": 1},
        {"batch_unit": "AUTHOR"},
        {"batch_unit": "AUTHOR", "authors_per_batch": 0},
        {"result_schema": pa.schema([POST_ID, SCORE])},
        {"result_schema": pa.schema([POST_ID, AUTHOR_ID.with_nullable(True)])},
        {"result_schema": pa.schema([POST_ID, AUTHOR_ID.with_type(pa.int64())])},
        {"result_schema": pa.schema([AUTHOR_ID, SCORE])},
        {"result_schema": pa.schema([POST_ID.with_nullable(True), AUTHOR_ID])},
        {"result_schema": pa.schema([POST_ID.with_type(pa.large_string()), AUTHOR_ID])},
        {"result_schema": pa.schema([POST_ID, AUTHOR_ID, SCORE, SCORE])},
        {"result_schema": pa.schema([POST_ID, AUTHOR_ID, AUTHOR_ID])},
    ],
)
def test_invalid_declaration_fails_at_construction(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(POST_MODULE, **change)  # type: ignore[arg-type]


def test_module_params_keep_dataset_id_and_reject_unknown_fields() -> None:
    params = ThresholdParams.model_validate({"dataset_id": 7, "threshold": 0.9})

    assert (params.dataset_id, params.threshold) == (7, 0.9)
    with pytest.raises(ValidationError):
        ThresholdParams.model_validate({"dataset_id": 7, "batch_size": 10})
    with pytest.raises(ValidationError):
        ThresholdParams.model_validate({"threshold": 0.9})
    with pytest.raises(ValidationError):
        params.threshold = 0.1  # type: ignore[misc]


AUTHOR_MODULE = AnalysisModule(
    name="post_count",
    version="1",
    params_model=AnalysisParams,
    batch_unit="AUTHOR",
    batch_size=100,
    authors_per_batch=1,
    result_schema=pa.schema([AUTHOR_ID, pa.field("post_count", pa.int64())]),
)
PARAMS = ThresholdParams(dataset_id=7, threshold=0.9)
PROVENANCE: dict[str, JsonValue] = {"models": {"org/model": "abc123"}}


@pytest.fixture
def dataset_dir(tmp_path: Path) -> Path:
    """The sample dataset: a1 keeps p1 and p2, a2 keeps p4, and a3 keeps no posts."""
    dataset_dir = tmp_path / "0123abcd"
    mapping = load_mapping(FIXTURES / "mapping.json")
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", mapping, dataset_dir)
    return dataset_dir


def _text_length(batch: Batch) -> BatchResult:
    table = pa.table(
        {
            "post_id": batch.table["post_id"],
            "author_id": batch.table["author_id"],
            "score": pc.cast(pc.utf8_length(batch.table["text"]), pa.float32()),
        },
        schema=POST_MODULE.result_schema,
    )
    return BatchResult(index=batch.index, table=table)


def _post_count(batch: Batch) -> BatchResult:
    counts = batch.table.group_by("author_id").aggregate([("post_seq", "count")])
    table = pa.table(
        {"author_id": counts["author_id"], "post_count": counts["post_seq_count"]},
        schema=AUTHOR_MODULE.result_schema,
    )
    return BatchResult(index=batch.index, table=table)


def _no_progress(done: int, total: int | None, *, starts_new_batches: bool = False) -> None:
    pass


def _returning(table: pa.Table) -> Processor:
    return lambda batch: BatchResult(index=batch.index, table=table)


class Run:
    def __init__(self, dataset_dir: Path, run_dir: Path) -> None:
        self.dataset_dir = dataset_dir
        self.run_dir = run_dir
        self.progress: list[tuple[int, int | None]] = []
        # The batches done when the first new one began, once per call that had one.
        self.new_batches_from: list[int] = []
        self.built: list[AnalysisParams] = []

    def __call__(
        self,
        module: AnalysisModule = POST_MODULE,
        process: Processor = _text_length,
        params: AnalysisParams = PARAMS,
        provenance: dict[str, JsonValue] = PROVENANCE,
    ) -> RunSummary:
        def build_processor(params: AnalysisParams) -> Processor:
            self.built.append(params)
            return process

        return run_analysis(
            module,
            params,
            self.dataset_dir,
            provenance,
            build_processor,
            self.run_dir,
            self._report,
        )

    def _report(self, done: int, total: int | None, *, starts_new_batches: bool = False) -> None:
        if starts_new_batches:
            self.new_batches_from.append(done)
        else:
            self.progress.append((done, total))

    def parts(self) -> list[str]:
        return sorted(path.name for path in self.run_dir.glob("part-*.parquet"))


@pytest.fixture
def run(dataset_dir: Path, tmp_path: Path) -> Run:
    return Run(dataset_dir, tmp_path / "run")


@pytest.mark.parametrize(("batch_size", "batches"), [(1, 3), (2, 2)])
def test_post_module_runs_one_batch_per_dao_batch(
    run: Run, dataset_dir: Path, batch_size: int, batches: int
) -> None:
    module = replace(POST_MODULE, batch_size=batch_size)

    summary = run(module)

    assert summary == RunSummary(processed=batches, skipped=0)
    assert run.built == [PARAMS]
    assert run.progress == [(done, batches) for done in range(1, batches + 1)]
    assert len(run.parts()) == batches
    rows = pa.concat_tables(pq.read_table(run.run_dir / part) for part in run.parts()).to_pylist()
    assert rows == [
        {"post_id": "p1", "author_id": "a1", "score": 11.0},
        {"post_id": "p2", "author_id": "a1", "score": 11.0},
        {"post_id": "p4", "author_id": "a2", "score": 10.0},
    ]
    stored = RunMetadata.model_validate_json((run.run_dir / "metadata.json").read_bytes())
    assert stored == RunMetadata(
        dataset_id=dataset_dir.name,
        batch_unit="POST",
        batch_size=batch_size,
        processor_id="example@1",
        config={"params": {"dataset_id": 7, "threshold": 0.9}, "provenance": PROVENANCE},
        selection=SelectionCount(
            authors=2,
            posts=3,
            populations=[PopulationCount(population=None, authors=2, posts=3)],
        ),
    )


def test_author_module_runs_whole_authors_and_counts_its_total(run: Run) -> None:
    summary = run(AUTHOR_MODULE, _post_count, AnalysisParams(dataset_id=7))

    # a3 has no posts, so there is no batch 2, and the total does not count it.
    assert summary == RunSummary(processed=2, skipped=0)
    assert run.built == [AnalysisParams(dataset_id=7)]
    assert run.progress == [(1, 2), (2, 2)]
    assert run.parts() == ["part-00000.parquet", "part-00001.parquet"]
    rows = [pq.read_table(run.run_dir / part).to_pylist() for part in run.parts()]
    assert rows == [[{"author_id": "a1", "post_count": 2}], [{"author_id": "a2", "post_count": 1}]]
    stored = RunMetadata.model_validate_json((run.run_dir / "metadata.json").read_bytes())
    assert (stored.batch_unit, stored.batch_size, stored.authors_per_batch) == ("AUTHOR", 100, 1)


def test_an_empty_result_in_the_declared_schema_completes_the_batch(run: Run) -> None:
    module = replace(POST_MODULE, batch_size=1)

    summary = run(module, _returning(POST_MODULE.result_schema.empty_table()))

    assert summary.processed == 3
    assert all(pq.read_table(run.run_dir / part).num_rows == 0 for part in run.parts())


@pytest.mark.parametrize(
    "schema",
    [
        pa.schema([POST_ID, AUTHOR_ID]),
        pa.schema([POST_ID, AUTHOR_ID, SCORE, pa.field("extra", pa.int8())]),
        pa.schema([POST_ID, AUTHOR_ID, SCORE.with_type(pa.float64())]),
        pa.schema([AUTHOR_ID, POST_ID, SCORE]),
        pa.schema([POST_ID, AUTHOR_ID.with_nullable(True), SCORE]),
    ],
    ids=["missing", "extra", "type", "order", "nullable"],
)
def test_a_result_in_another_schema_fails_before_it_is_saved(run: Run, schema: pa.Schema) -> None:
    with pytest.raises(ValueError, match="returned schema"):
        run(process=_returning(schema.empty_table()))

    assert run.parts() == []


@pytest.mark.parametrize("column", ["author_id", "post_id"])
def test_a_null_identity_fails_before_it_is_saved(run: Run, column: str) -> None:
    row = {"post_id": "p1", "author_id": "a1", "score": 1.0} | {column: None}
    table = pa.Table.from_pylist([row], schema=POST_MODULE.result_schema)

    with pytest.raises(ValueError, match=f"nulls in {column}"):
        run(process=_returning(table))

    assert run.parts() == []


def test_an_author_run_s_total_counts_batches_of_authors_per_batch_authors(run: Run) -> None:
    # a1 and a2 share batch 0; a3, alone in batch 1, has no posts.
    summary = run(
        replace(AUTHOR_MODULE, authors_per_batch=2), _post_count, AnalysisParams(dataset_id=7)
    )

    assert summary == RunSummary(processed=1, skipped=0)
    assert run.progress == [(1, 1)]


def test_a_resumed_run_skips_saved_batches_and_continues_the_progress(run: Run) -> None:
    def failing_on_batch_1(batch: Batch) -> BatchResult:
        if batch.index == 1:
            raise RuntimeError("processor failed")
        return _text_length(batch)

    with pytest.raises(RuntimeError, match="processor failed"):
        run(replace(POST_MODULE, batch_size=1), failing_on_batch_1)
    run.progress.clear()
    processed: list[int] = []

    def recording(batch: Batch) -> BatchResult:
        processed.append(batch.index)
        return _text_length(batch)

    summary = run(replace(POST_MODULE, batch_size=1), recording)

    assert summary == RunSummary(processed=2, skipped=1)
    assert len(run.built) == 2
    assert processed == [1, 2]
    assert run.progress == [(1, 3), (2, 3), (3, 3)]
    assert run.new_batches_from == [0, 1]
    assert run.parts() == ["part-00000.parquet", "part-00001.parquet", "part-00002.parquet"]


@pytest.mark.parametrize(
    "change",
    [
        {"module": replace(POST_MODULE, version="2")},
        {"module": replace(POST_MODULE, batch_size=2)},
        {"params": ThresholdParams(dataset_id=7, threshold=0.1)},
        {"provenance": {"models": {"org/model": "def456"}}},
    ],
    ids=["version", "batch_size", "params", "provenance"],
)
def test_resuming_with_other_settings_fails_as_a_config_change(
    run: Run, change: dict[str, object]
) -> None:
    run(process=_returning(POST_MODULE.result_schema.empty_table()))

    with pytest.raises(RunConfigChangedError) as raised:
        run(**change)  # type: ignore[arg-type]

    assert isinstance(raised.value.__cause__, RunMetadataMismatchError)
    assert len(run.built) == 1
    assert str(run.run_dir) not in raised.value.message


def test_corrupted_metadata_is_not_a_config_change(run: Run) -> None:
    run.run_dir.mkdir()
    (run.run_dir / "metadata.json").write_text('{"dataset_id": ')

    with pytest.raises(ValidationError):
        run()

    assert run.built == []


def test_a_superseded_worker_stops_before_the_next_batch(run: Run) -> None:
    def superseded(done: int, total: int | None, *, starts_new_batches: bool = False) -> None:
        if done == 1:
            raise JobSupersededError("a newer attempt owns the job")

    with pytest.raises(JobSupersededError):
        run_analysis(
            replace(POST_MODULE, batch_size=1),
            PARAMS,
            run.dataset_dir,
            {},
            lambda params: _text_length,
            run.run_dir,
            superseded,
        )

    assert run.parts() == ["part-00000.parquet"]


def test_the_processor_is_built_after_the_run_metadata_is_saved(run: Run) -> None:
    saved_when_built: list[bool] = []

    def build_processor(params: ThresholdParams) -> Processor:
        saved_when_built.append((run.run_dir / "metadata.json").is_file())
        return _text_length

    run_analysis(
        POST_MODULE, PARAMS, run.dataset_dir, PROVENANCE, build_processor, run.run_dir, _no_progress
    )

    assert saved_when_built == [True]


def test_a_processor_that_fails_to_build_leaves_a_run_that_resumes(run: Run) -> None:
    def failing(params: ThresholdParams) -> Processor:
        raise RuntimeError("model download failed")

    with pytest.raises(RuntimeError, match="model download failed"):
        run_analysis(
            POST_MODULE, PARAMS, run.dataset_dir, PROVENANCE, failing, run.run_dir, _no_progress
        )

    assert run.parts() == []
    assert run() == RunSummary(processed=1, skipped=0)


def test_the_first_fencing_check_comes_after_the_build_and_before_the_first_batch(run: Run) -> None:
    """report_progress is the only fencing check, so the build runs unchecked.

    That is why ADR 0005 (decision 3) applies the batch time limit to build_processor too.
    """
    events: list[str] = []

    def build_processor(params: ThresholdParams) -> Processor:
        events.append("build")

        def process(batch: Batch) -> BatchResult:
            events.append(f"process {batch.index}")
            return _text_length(batch)

        return process

    def superseded(done: int, total: int | None, *, starts_new_batches: bool = False) -> None:
        events.append(f"check {done}")
        raise JobSupersededError("a newer attempt owns the job")

    with pytest.raises(JobSupersededError):
        run_analysis(
            replace(POST_MODULE, batch_size=1),
            PARAMS,
            run.dataset_dir,
            PROVENANCE,
            build_processor,
            run.run_dir,
            superseded,
        )

    assert events == ["build", "check 0"]
    assert run.parts() == []


class ThresholdParamsWithoutThreshold(AnalysisParams):
    pass


class ThresholdParamsWithRequiredModel(ThresholdParams):
    model: str


STORED_PARAMS = PARAMS.model_dump(mode="json")


def test_valid_stored_params_parse_to_the_module_s_model(run: Run) -> None:
    assert parse_run_params(ThresholdParams, STORED_PARAMS, run.run_dir) == PARAMS


@pytest.mark.parametrize(
    "params_model", [ThresholdParamsWithoutThreshold, ThresholdParamsWithRequiredModel]
)
def test_params_the_run_started_with_that_no_longer_validate_are_a_config_change(
    run: Run, params_model: type[AnalysisParams]
) -> None:
    run(process=_returning(POST_MODULE.result_schema.empty_table()))

    with pytest.raises(RunConfigChangedError) as raised:
        parse_run_params(params_model, STORED_PARAMS, run.run_dir)

    assert isinstance(raised.value.__cause__, ValidationError)


def test_invalid_params_before_the_run_started_stay_a_validation_error(run: Run) -> None:
    with pytest.raises(ValidationError):
        parse_run_params(ThresholdParamsWithoutThreshold, STORED_PARAMS, run.run_dir)


def test_invalid_params_the_run_did_not_start_with_stay_a_validation_error(run: Run) -> None:
    run(process=_returning(POST_MODULE.result_schema.empty_table()))

    with pytest.raises(ValidationError):
        parse_run_params(ThresholdParams, {"dataset_id": "seven"}, run.run_dir)


@pytest.mark.parametrize(
    "metadata",
    [
        '{"dataset_id": ',
        RunMetadata(
            dataset_id="0123abcd", batch_unit="POST", batch_size=100, processor_id="example@1"
        ).model_dump_json(),
    ],
    ids=["corrupted", "without_config"],
)
def test_invalid_params_with_metadata_that_proves_nothing_stay_a_validation_error(
    run: Run, metadata: str
) -> None:
    run.run_dir.mkdir()
    (run.run_dir / "metadata.json").write_text(metadata)

    with pytest.raises(ValidationError):
        parse_run_params(ThresholdParamsWithoutThreshold, STORED_PARAMS, run.run_dir)


def test_a_new_param_with_a_default_after_the_run_started_is_a_config_change(run: Run) -> None:
    class ThresholdParamsWithModel(ThresholdParams):
        model: str = "org/model"

    run(process=_returning(POST_MODULE.result_schema.empty_table()))
    params = parse_run_params(ThresholdParamsWithModel, STORED_PARAMS, run.run_dir)

    with pytest.raises(RunConfigChangedError):
        run(params=params)

    assert len(run.built) == 1


# --- Choosing the authors of a run (#185) ---


def _choice(population: str | None, authors: int | None = None) -> PopulationChoice:
    return PopulationChoice(population=population, authors=authors)


AUTHORS = [(0, "doctors"), (1, "nurses"), (2, "doctors"), (3, None), (4, "doctors"), (5, "nurses")]


def test_a_population_in_full_takes_all_its_authors_in_order() -> None:
    assert choose_authors(AUTHORS, [_choice("nurses"), _choice(None)], seed=None) == [1, 3, 5]


def test_a_sample_is_the_same_for_the_same_seed_and_differs_between_seeds() -> None:
    sample = choose_authors(AUTHORS, [_choice("doctors", 2)], seed=1)

    assert len(sample) == 2
    assert set(sample) <= {0, 2, 4}
    assert choose_authors(AUTHORS, [_choice("doctors", 2)], seed=1) == sample
    samples = {tuple(choose_authors(AUTHORS, [_choice("doctors", 2)], seed)) for seed in range(20)}
    assert len(samples) > 1


def test_one_population_s_sample_does_not_depend_on_the_others() -> None:
    alone = choose_authors(AUTHORS, [_choice("doctors", 1)], seed=5)
    with_nurses = choose_authors(AUTHORS, [_choice("nurses"), _choice("doctors", 1)], seed=5)

    assert with_nurses == sorted([*alone, 1, 5])


def test_a_sample_as_large_as_its_population_takes_all_of_it_without_a_seed() -> None:
    assert choose_authors(AUTHORS, [_choice("nurses", 5)], seed=None) == [1, 5]


def test_choosing_the_authors_without_a_population_when_every_author_has_one_fails() -> None:
    with_population = [(seq, population) for seq, population in AUTHORS if population]

    with pytest.raises(PopulationWithoutAuthorsError, match="without a population"):
        choose_authors(with_population, [_choice("doctors"), _choice(None)], seed=None)


def test_a_sample_without_a_seed_fails() -> None:
    with pytest.raises(ValueError, match="sample_seed"):
        choose_authors(AUTHORS, [_choice("doctors", 1)], seed=None)


def test_params_reject_a_population_chosen_twice_or_an_empty_choice() -> None:
    with pytest.raises(ValidationError, match="only once"):
        AnalysisParams(dataset_id=7, populations=[_choice("doctors"), _choice("doctors", 1)])
    with pytest.raises(ValidationError):
        AnalysisParams(dataset_id=7, populations=[])
    with pytest.raises(ValidationError):
        AnalysisParams(dataset_id=7, populations=[_choice("doctors", 0)])


def test_params_without_a_choice_dump_as_before_the_choice_existed() -> None:
    assert PARAMS.model_dump(mode="json") == {"dataset_id": 7, "threshold": 0.9}
    chosen = ThresholdParams(dataset_id=7, populations=[_choice("IL", 1)], sample_seed=3)
    assert chosen.model_dump(mode="json") == {
        "dataset_id": 7,
        "populations": [{"population": "IL", "authors": 1}],
        "sample_seed": 3,
        "threshold": 0.5,
    }


def test_with_sample_seed_draws_a_seed_only_for_a_sample_that_has_none() -> None:
    sampled = AnalysisParams(dataset_id=7, populations=[_choice("IL", 1)])
    seeded = sampled.model_copy(update={"sample_seed": 3})
    in_full = AnalysisParams(dataset_id=7, populations=[_choice("IL")])

    assert isinstance(with_sample_seed(sampled).sample_seed, int)
    assert with_sample_seed(seeded) is seeded
    assert with_sample_seed(in_full) is in_full
    assert with_sample_seed(AnalysisParams(dataset_id=7)).sample_seed is None


@pytest.fixture
def run_with_populations(tmp_path: Path) -> Run:
    """The sample dataset with country as its population: a1 and a3 are IL, a2 is US."""
    dataset_dir = tmp_path / "0123abcd"
    mapping = load_mapping(FIXTURES / "mapping.json")
    mapping = mapping.model_copy(
        update={"authors": mapping.authors.model_copy(update={"population": "country"})}
    )
    build_dataset(FIXTURES / "authors.csv", FIXTURES / "posts.csv", mapping, dataset_dir)
    return Run(dataset_dir, tmp_path / "run")


def _rows(run: Run) -> list[dict[str, object]]:
    return [row for part in run.parts() for row in pq.read_table(run.run_dir / part).to_pylist()]


def test_an_author_module_analyzes_only_the_chosen_population(run_with_populations: Run) -> None:
    params = AnalysisParams(dataset_id=7, populations=[_choice("US")])

    summary = run_with_populations(AUTHOR_MODULE, _post_count, params)

    assert summary == RunSummary(processed=1, skipped=0)
    assert run_with_populations.progress == [(1, 1)]
    assert _rows(run_with_populations) == [{"author_id": "a2", "post_count": 1}]
    stored = RunMetadata.model_validate_json(
        (run_with_populations.run_dir / "metadata.json").read_bytes()
    )
    assert stored.config["params"] == {
        "dataset_id": 7,
        "populations": [{"population": "US", "authors": None}],
    }


def test_a_post_module_counts_its_total_over_the_chosen_authors(run_with_populations: Run) -> None:
    params = ThresholdParams(dataset_id=7, populations=[_choice("IL")])

    summary = run_with_populations(replace(POST_MODULE, batch_size=1), params=params)

    assert summary == RunSummary(processed=2, skipped=0)
    assert run_with_populations.progress == [(1, 2), (2, 2)]
    assert [row["post_id"] for row in _rows(run_with_populations)] == ["p1", "p2"]


def test_a_population_with_no_authors_fails_before_the_processor_is_built(
    run_with_populations: Run,
) -> None:
    params = ThresholdParams(dataset_id=7, populations=[_choice("IL"), _choice("FR")])

    with pytest.raises(PopulationWithoutAuthorsError, match="FR"):
        run_with_populations(params=params)

    assert run_with_populations.built == []
    assert run_with_populations.progress == []


# Seed 11 drew a3 before authors without posts were left out of the draw.
@pytest.mark.parametrize("seed", [2, 11])
def test_a_sample_draws_only_authors_with_posts_and_a_resume_the_same(
    run_with_populations: Run, seed: int
) -> None:
    # IL is a1 and a3, and a3 kept no posts.
    params = AnalysisParams(dataset_id=7, populations=[_choice("IL", 1)], sample_seed=seed)
    run_with_populations(AUTHOR_MODULE, _post_count, params)

    summary = run_with_populations(AUTHOR_MODULE, _post_count, params)

    assert summary == RunSummary(processed=0, skipped=1)
    # The resume reports the same total as the first attempt.
    assert run_with_populations.progress == [(1, 1), (1, 1)]
    assert _rows(run_with_populations) == [{"author_id": "a1", "post_count": 2}]


def test_the_authors_to_draw_from_are_those_with_posts(run_with_populations: Run) -> None:
    dao = ParquetDAO(run_with_populations.dataset_dir)

    assert [population for _, population in dao.list_author_populations()] == ["IL", "US"]


# Post filters (#252), over the dated dataset: IL is a1 and a3, US is a2 and a4.


@pytest.fixture
def filtered_run(tmp_path: Path) -> Run:
    return Run(build_dated_dataset(tmp_path), tmp_path / "run")


def _recording(processor: Processor, seen: list[str]) -> Processor:
    def process(batch: Batch) -> BatchResult:
        seen.extend(batch.table["post_id"].to_pylist())
        return processor(batch)

    return process


def _stored_selection(run: Run) -> SelectionCount | None:
    return RunMetadata.model_validate_json((run.run_dir / "metadata.json").read_bytes()).selection


def test_a_post_module_sees_only_the_posts_the_filters_keep(filtered_run: Run) -> None:
    params = ThresholdParams(dataset_id=7, post_filters=[ENGLISH])
    seen: list[str] = []

    summary = filtered_run(
        replace(POST_MODULE, batch_size=1), _recording(_text_length, seen), params
    )

    assert seen == ["p1", "p3", "p4", "p5"]
    assert summary == RunSummary(processed=4, skipped=0)
    assert filtered_run.progress[-1] == (4, 4)
    stored = RunMetadata.model_validate_json((filtered_run.run_dir / "metadata.json").read_bytes())
    assert stored.config["params"] == {
        "dataset_id": 7,
        "post_filters": [{"kind": "languages", "languages": ["en"]}],
        "threshold": 0.5,
    }


def test_an_author_module_sees_only_the_posts_the_filters_keep(filtered_run: Run) -> None:
    params = AnalysisParams(dataset_id=7, post_filters=[IN_2021])
    seen: list[str] = []

    summary = filtered_run(AUTHOR_MODULE, _recording(_post_count, seen), params)

    assert seen == ["p2", "p3"]
    assert summary == RunSummary(processed=2, skipped=0)
    assert _rows(filtered_run) == [
        {"author_id": "a1", "post_count": 1},
        {"author_id": "a2", "post_count": 1},
    ]


@pytest.mark.parametrize("module", [replace(POST_MODULE, batch_size=1), AUTHOR_MODULE])
@pytest.mark.parametrize(
    "choice",
    [
        pytest.param({}, id="everything"),
        pytest.param({"post_filters": [ENGLISH]}, id="filters"),
        pytest.param({"populations": [_choice("US")]}, id="a population"),
        pytest.param(
            {
                "populations": [_choice("IL"), _choice("US")],
                "post_filters": [DateRange(last_day=date(2021, 6, 30))],
            },
            id="populations and filters",
        ),
        pytest.param(
            {"populations": [_choice("IL", 1)], "sample_seed": 4, "post_filters": [ENGLISH]},
            id="a sample and filters",
        ),
    ],
)
def test_the_total_is_the_batches_processed_and_the_count_what_was_read(
    filtered_run: Run, module: AnalysisModule, choice: dict[str, object]
) -> None:
    params = ThresholdParams.model_validate({"dataset_id": 7, **choice})
    process = _text_length if module.batch_unit == "POST" else _post_count
    seen: list[str] = []

    summary = filtered_run(module, _recording(process, seen), params)

    assert filtered_run.progress[-1] == (summary.processed, summary.processed)
    selection = _stored_selection(filtered_run)
    assert selection is not None
    assert selection.posts == len(seen)
    authors = {row["author_id"] for row in _rows(filtered_run)}
    assert selection.authors == len(authors)


@pytest.mark.parametrize(
    ("populations", "post_filters"),
    [
        pytest.param(None, [IN_2021], id="filters"),
        pytest.param(["US", "IL"], [ENGLISH], id="populations and filters"),
        pytest.param(["IL"], None, id="a population"),
    ],
)
def test_a_run_without_a_sample_reads_what_count_selection_counts(
    filtered_run: Run, populations: list[str] | None, post_filters: list[PostFilter] | None
) -> None:
    counted = ParquetDAO(filtered_run.dataset_dir).count_selection(
        PostSelection(post_filters=post_filters or [])
    )
    if populations is not None:
        counted = counted.of_populations(populations)
    params = ThresholdParams(
        dataset_id=7,
        populations=None if populations is None else [_choice(name) for name in populations],
        post_filters=post_filters,
    )

    filtered_run(params=params)

    stored = _stored_selection(filtered_run)
    assert stored is not None
    assert (stored.authors, stored.posts) == (counted.authors, counted.posts)
    by_population = sorted(counted.populations, key=lambda count: str(count.population))
    assert stored.populations == by_population
    assert len(_rows(filtered_run)) == counted.posts


@pytest.mark.parametrize("seed", range(6))
def test_a_sample_draws_only_authors_with_a_kept_post_and_a_resume_the_same(
    filtered_run: Run, seed: int
) -> None:
    # Of IL, only a1 wrote in Hebrew.
    params = AnalysisParams(
        dataset_id=7,
        populations=[_choice("IL", 1)],
        sample_seed=seed,
        post_filters=[Languages(languages=["he"])],
    )
    filtered_run(AUTHOR_MODULE, _post_count, params)

    summary = filtered_run(AUTHOR_MODULE, _post_count, params)

    assert summary == RunSummary(processed=0, skipped=1)
    assert _rows(filtered_run) == [{"author_id": "a1", "post_count": 1}]


def test_a_resume_reads_exactly_the_posts_the_first_attempt_would_have(filtered_run: Run) -> None:
    params = ThresholdParams(dataset_id=7, post_filters=[ENGLISH])

    def failing_on_batch_1(batch: Batch) -> BatchResult:
        if batch.index == 1:
            raise RuntimeError("processor failed")
        return _text_length(batch)

    with pytest.raises(RuntimeError, match="processor failed"):
        filtered_run(replace(POST_MODULE, batch_size=1), failing_on_batch_1, params)
    seen: list[str] = []

    summary = filtered_run(
        replace(POST_MODULE, batch_size=1), _recording(_text_length, seen), params
    )

    assert summary == RunSummary(processed=3, skipped=1)
    assert seen == ["p3", "p4", "p5"]
    assert [row["post_id"] for row in _rows(filtered_run)] == ["p1", "p3", "p4", "p5"]


@pytest.mark.parametrize(
    "other_filters",
    [
        pytest.param(None, id="none"),
        pytest.param([IN_2021], id="other filters"),
        pytest.param([ENGLISH, IN_2021], id="one more"),
    ],
)
def test_a_run_with_other_filters_cannot_resume_it(
    filtered_run: Run, other_filters: list[PostFilter] | None
) -> None:
    filtered_run(params=ThresholdParams(dataset_id=7, post_filters=[ENGLISH]))

    with pytest.raises(RunConfigChangedError):
        filtered_run(params=ThresholdParams(dataset_id=7, post_filters=other_filters))


def test_a_run_recorded_before_its_selection_was_resumes_and_keeps_no_count(run: Run) -> None:
    run(replace(POST_MODULE, batch_size=1), _returning(POST_MODULE.result_schema.empty_table()))
    metadata_path = run.run_dir / "metadata.json"
    before = json.loads(metadata_path.read_bytes())
    del before["selection"]
    metadata_path.write_text(json.dumps(before))
    (run.run_dir / "part-00002.parquet").unlink()

    summary = run(replace(POST_MODULE, batch_size=1))

    assert summary == RunSummary(processed=1, skipped=2)
    assert json.loads(metadata_path.read_bytes()) == before


@pytest.mark.parametrize(
    "stored",
    [
        '{"dataset_id":7,"threshold":0.9}',
        '{"dataset_id":7,"populations":[{"population":"IL","authors":1}],'
        '"sample_seed":3,"threshold":0.5}',
    ],
)
def test_params_stored_before_the_filters_serialize_byte_for_byte_as_before(stored: str) -> None:
    assert ThresholdParams.model_validate_json(stored).model_dump_json() == stored


def test_a_new_filter_is_one_class_and_works_in_a_run(filtered_run: Run) -> None:
    class EvenPostSeq(PostFilterBase):
        kind: Literal["even_post_seq"] = "even_post_seq"

        def predicate(self) -> tuple[str, list[object]]:
            return "post_seq % 2 = 0", []

    class EvenParams(AnalysisParams):
        post_filters: (
            list[Annotated[DateRange | Languages | EvenPostSeq, Field(discriminator="kind")]] | None
        ) = None

    params = EvenParams.model_validate(
        {
            "dataset_id": 7,
            "post_filters": [{"kind": "even_post_seq"}, {"kind": "languages", "languages": ["en"]}],
        }
    )
    seen: list[str] = []

    summary = filtered_run(
        replace(POST_MODULE, batch_size=1), _recording(_text_length, seen), params
    )

    # post_seq 0, 2 and 4 are p1, p3 and p5, all in English.
    assert seen == ["p1", "p3", "p5"]
    assert filtered_run.progress[-1] == (summary.processed, 3)
