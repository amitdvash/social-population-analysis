"""The post filters and the selection the dataset query applies (#252)."""

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.datasets.parquet_dao import ParquetDAO
from src.shared.analysis import AnalysisParams
from src.shared.post_selection import DateRange, Languages, PostSelection
from src.shared.types import PopulationCount, SelectionCount
from tests.datasets.helpers import ENGLISH, IN_2021, build_dated_dataset


@pytest.fixture
def dao(tmp_path: Path) -> ParquetDAO:
    return ParquetDAO(build_dated_dataset(tmp_path), batch_size=2)


def post_ids(dao: ParquetDAO, selection: PostSelection) -> list[str]:
    return [
        row["post_id"]
        for _, batch in dao.iter_post_batches(selection, columns=["post_id"])
        for row in batch.to_pylist()
    ]


@pytest.mark.parametrize(
    ("post_filters", "expected"),
    [
        pytest.param([IN_2021], ["p2", "p3"], id="a date range"),
        pytest.param([ENGLISH], ["p1", "p3", "p4", "p5"], id="languages"),
        pytest.param([IN_2021, ENGLISH], ["p3"], id="both"),
        pytest.param([DateRange(first_day=date(2022, 1, 1))], ["p4", "p6"], id="from a day on"),
        pytest.param([DateRange(last_day=date(2020, 12, 31))], ["p1", "p5"], id="up to a day"),
        pytest.param([Languages(languages=["he", "fr"])], ["p2", "p6"], id="two languages"),
    ],
)
def test_the_query_returns_only_the_posts_every_filter_keeps(
    dao: ParquetDAO, post_filters: list[DateRange | Languages], expected: list[str]
) -> None:
    assert post_ids(dao, PostSelection(post_filters=post_filters)) == expected


def test_a_day_is_a_utc_day(dao: ParquetDAO) -> None:
    # p5 was written at 23:30 UTC on 31 December 2020.
    new_year = DateRange(first_day=date(2021, 1, 1), last_day=date(2021, 1, 1))
    last_day = DateRange(first_day=date(2020, 12, 31), last_day=date(2020, 12, 31))

    assert post_ids(dao, PostSelection(post_filters=[new_year])) == []
    assert post_ids(dao, PostSelection(post_filters=[last_day])) == ["p5"]


def test_filters_apply_to_the_chosen_authors_only(dao: ParquetDAO) -> None:
    a2, a3 = 1, 2

    assert post_ids(dao, PostSelection(author_seqs=[a2, a3], post_filters=[ENGLISH])) == [
        "p3",
        "p4",
        "p5",
    ]


def test_a_value_is_bound_never_written_into_the_sql(dao: ParquetDAO) -> None:
    sneaky = Languages(languages=["en') OR ('1'='1"])

    assert post_ids(dao, PostSelection(post_filters=[sneaky])) == []


def test_the_batches_count_only_the_selected_posts(dao: ParquetDAO) -> None:
    assert dao.num_batches() == 3
    assert dao.num_batches(PostSelection(post_filters=[ENGLISH])) == 2
    assert dao.num_batches(PostSelection(post_filters=[IN_2021, ENGLISH])) == 1
    assert dao.num_batches(PostSelection(post_filters=[Languages(languages=["fr"])])) == 0


def test_the_authors_to_choose_from_have_a_post_the_filters_keep(dao: ParquetDAO) -> None:
    assert dao.list_author_populations() == [(0, "IL"), (1, "US"), (2, "IL"), (3, "US")]
    assert dao.list_author_populations([IN_2021]) == [(0, "IL"), (1, "US")]
    assert dao.list_author_populations([Languages(languages=["he"])]) == [(0, "IL"), (3, "US")]


def test_count_selection_counts_authors_and_posts_per_population(dao: ParquetDAO) -> None:
    assert dao.count_selection(PostSelection(post_filters=[ENGLISH])) == SelectionCount(
        authors=3,
        posts=4,
        populations=[
            PopulationCount(population="IL", authors=2, posts=2),
            PopulationCount(population="US", authors=1, posts=2),
        ],
    )
    assert dao.count_selection(PostSelection(author_seqs=[3])) == SelectionCount(
        authors=1, posts=1, populations=[PopulationCount(population="US", authors=1, posts=1)]
    )


def test_a_count_of_chosen_populations_keeps_their_order_and_counts_an_empty_one() -> None:
    count = SelectionCount(
        authors=3,
        posts=4,
        populations=[
            PopulationCount(population="IL", authors=2, posts=2),
            PopulationCount(population="US", authors=1, posts=2),
        ],
    )

    assert count.of_populations(["US", None]) == SelectionCount(
        authors=1,
        posts=2,
        populations=[
            PopulationCount(population="US", authors=1, posts=2),
            PopulationCount(population=None, authors=0, posts=0),
        ],
    )


@pytest.mark.parametrize(
    "date_range",
    [
        pytest.param({}, id="no end"),
        pytest.param({"first_day": "2021-02-01", "last_day": "2021-01-31"}, id="reversed"),
    ],
)
def test_a_date_range_needs_an_end_and_its_ends_in_order(date_range: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        AnalysisParams.model_validate(
            {"dataset_id": 7, "post_filters": [{"kind": "date_range", **date_range}]}
        )


@pytest.mark.parametrize(
    "post_filters",
    [
        pytest.param([], id="an empty list"),
        pytest.param([{"kind": "languages", "languages": []}], id="no language"),
        pytest.param([{"kind": "languages", "languages": [" "]}], id="a blank language"),
        pytest.param([{"kind": "retweets"}], id="an unknown kind"),
        pytest.param([{"kind": "languages", "languages": ["en"], "x": 1}], id="an unknown field"),
    ],
)
def test_params_refuse_invalid_filters(post_filters: list[object]) -> None:
    with pytest.raises(ValidationError):
        AnalysisParams.model_validate({"dataset_id": 7, "post_filters": post_filters})


def test_params_keep_their_filters_by_kind_through_json() -> None:
    params = AnalysisParams(dataset_id=7, post_filters=[IN_2021, ENGLISH])

    dumped = params.model_dump(mode="json")

    assert dumped == {
        "dataset_id": 7,
        "post_filters": [
            {"kind": "date_range", "first_day": "2021-01-01", "last_day": "2021-12-31"},
            {"kind": "languages", "languages": ["en"]},
        ],
    }
    assert AnalysisParams.model_validate(dumped) == params
