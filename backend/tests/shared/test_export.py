import base64
import csv
import io
import json
import zipfile
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import IO, Any

import pyarrow as pa
import pytest
from openpyxl import load_workbook

from src.shared import export
from src.shared.exceptions import NotExportableToExcelError
from src.shared.export import add_population, build_xlsx, iter_csv, iter_file
from src.shared.result_store import ParquetResultStore, StoredResults
from src.shared.types import BatchResult, RunMetadata

FORMULA_LIKE = ["=1+1", "+1", "-1", "@handle", "https://example.com", "007"]


def csv_rows(table: pa.Table) -> list[list[str]]:
    content = b"".join(iter_csv(table.schema, [table])).decode("utf-8")
    return list(csv.reader(io.StringIO(content, newline="")))


def xlsx(table: pa.Table, about: list[tuple[str, str]] | None = None) -> IO[bytes]:
    return build_xlsx(table.schema, [table], table.num_rows, about or [])


def xlsx_rows(table: pa.Table) -> list[tuple[Any, ...]]:
    return list(load_workbook(xlsx(table))["Results"].iter_rows(values_only=True))


def test_population_follows_each_row_s_author_and_keeps_the_rows() -> None:
    table = pa.table({"author_id": ["a2", "a1", "a3", "a2"], "score": [1, 2, 3, 4]})

    joined = add_population(table, {"a1": "left", "a2": "right", "a9": "left"})

    assert joined.to_pydict() == {
        "author_id": ["a2", "a1", "a3", "a2"],
        "score": [1, 2, 3, 4],
        "population": ["right", "left", None, "right"],
    }


def test_population_is_a_text_column_when_no_author_has_one() -> None:
    joined = add_population(pa.table({"author_id": ["a1"]}), {})

    assert joined.schema.field("population").type == pa.string()
    assert joined["population"].to_pylist() == [None]


def test_csv_has_one_header_and_one_chunk_per_table() -> None:
    table = pa.table({"author_id": ["a1", "a2"], "score": [0.5, None]})

    chunks = list(iter_csv(table.schema, [table, table.slice(0, 0), table.slice(0, 1)]))

    assert chunks == [b'"author_id","score"\n', b'"a1",0.5\n"a2",\n', b"", b'"a1",0.5\n']


def test_csv_without_rows_still_has_its_header() -> None:
    schema = pa.schema([("author_id", pa.string()), ("labels", pa.list_(pa.string()))])

    assert b"".join(iter_csv(schema, [])) == b'"author_id","labels"\n'


def test_csv_keeps_text_exactly_as_stored() -> None:
    texts = [*FORMULA_LIKE, 'a "quoted", text\nover two lines', "שלום 👋", " padded "]

    assert csv_rows(pa.table({"text": texts})) == [["text"], *([text] for text in texts)]


def test_csv_tells_a_null_from_an_empty_text() -> None:
    table = pa.table({"n": [1, 2], "text": ["", None]})

    assert b"".join(iter_csv(table.schema, [table])) == b'"n","text"\n1,""\n2,\n'


NESTED: list[tuple[pa.Array, list[Any]]] = [
    (pa.array([["a", None], None, []], pa.list_(pa.string())), [["a", None], None, []]),
    (pa.array([[1, 2], None], pa.list_(pa.int8(), 2)), [[1, 2], None]),
    (pa.array([[2**60]], pa.large_list(pa.int64())), [[2**60]]),
    (
        pa.array([{"label": "joy", "scores": [0.5]}, None, {"label": None, "scores": None}]),
        [{"label": "joy", "scores": [0.5]}, None, {"label": None, "scores": None}],
    ),
    (
        pa.array([[("k", 1)], None], pa.map_(pa.string(), pa.int64())),
        [[{"key": "k", "value": 1}], None],
    ),
    (
        # Nanoseconds do not fit in a Python datetime.
        pa.array([[1]], pa.list_(pa.timestamp("ns"))),
        [["1970-01-01 00:00:00.000000001"]],
    ),
]


@pytest.mark.parametrize(
    ("column", "expected"),
    NESTED,
    ids=lambda value: "" if isinstance(value, list) else str(value.type),
)
def test_nested_values_are_json_in_both_formats(column: pa.Array, expected: list[Any]) -> None:
    # The first column keeps a row whose value is null from being an empty line.
    table = pa.table({"row": range(len(column)), "value": column})

    from_csv = [row[1] for row in csv_rows(table)[1:]]
    from_xlsx = [row[1] for row in xlsx_rows(table)[1:]]

    assert [json.loads(text) if text else None for text in from_csv] == expected
    assert [json.loads(text) if text else None for text in from_xlsx] == expected


@pytest.mark.parametrize(
    ("column", "text"),
    [
        (pa.array([date(1850, 1, 2)]), "1850-01-02"),
        (
            pa.array([datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)], pa.timestamp("s", "UTC")),
            "2026-01-02 03:04:05Z",
        ),
        (pa.array([Decimal("1.20")]), "1.20"),
        (pa.array([b"\xff\x00"]), base64.b64encode(b"\xff\x00").decode()),
        (pa.array(["joy"]).dictionary_encode(), "joy"),
        (pa.array(["joy"], pa.string_view()), "joy"),
        (pa.array([2**64 - 1], pa.uint64()), "18446744073709551615"),
        (pa.array([float("nan")]), "nan"),
        (pa.array([float("-inf")]), "-inf"),
    ],
    ids=lambda value: value if isinstance(value, str) else str(value.type),
)
def test_values_excel_has_no_exact_cell_for_are_the_same_text_in_both_formats(
    column: pa.Array, text: str
) -> None:
    table = pa.table({"value": column})

    assert csv_rows(table)[1:] == [[text]]
    assert xlsx_rows(table)[1:] == [(text,)]


def test_xlsx_writes_numbers_and_booleans_natively_and_leaves_nulls_empty() -> None:
    table = pa.table(
        {
            "flag": [True, False, None],
            "count": pa.array([2**53, -(2**53), None]),
            "score": [0.25, -1.5, None],
            "row": [1, 2, 3],
        }
    )

    assert xlsx_rows(table) == [
        ("flag", "count", "score", "row"),
        (True, 2**53, 0.25, 1),
        (False, -(2**53), -1.5, 2),
        (None, None, None, 3),
    ]


@pytest.mark.parametrize("kind", [pa.float16(), pa.float32()], ids=str)
def test_low_precision_scores_are_the_same_number_in_both_formats(kind: pa.DataType) -> None:
    scores = [0.1, 0.9, 1e-4, float("nan"), None]
    table = pa.table(
        {
            "row": range(len(scores)),
            "score": pa.array(scores, kind),
            "nested": pa.array([[0.1]] * len(scores), pa.list_(kind)),
        }
    )

    from_csv = csv_rows(table)[1:]
    from_xlsx = xlsx_rows(table)[1:]

    assert [row[1] for row in from_xlsx[:2]] == [float(row[1]) for row in from_csv[:2]]
    assert [row[1] for row in from_csv[3:]] == ["nan", ""]
    assert [row[1] for row in from_xlsx[3:]] == ["nan", None]
    assert pa.array([float(row[1]) for row in from_csv[:3]], kind).equals(
        pa.array(scores[:3], kind)
    )
    assert {row[2] for row in [*from_csv, *from_xlsx]} == {f"[{from_csv[0][1]}]"}


def test_xlsx_writes_integers_a_double_cannot_hold_as_text() -> None:
    table = pa.table({"post_seq": [2**53 + 1, -(2**53) - 1]})

    assert xlsx_rows(table)[1:] == [("9007199254740993",), ("-9007199254740993",)]


def test_xlsx_text_is_never_a_formula_a_link_or_a_number() -> None:
    texts = [*FORMULA_LIKE, "<r><t>x</t></r>", "_x0041_"]

    sheet = load_workbook(xlsx(pa.table({"text": texts})))["Results"]

    cells = [sheet.cell(row, 1) for row in range(2, len(texts) + 2)]
    assert all(cell.data_type in ("s", "inlineStr") and cell.hyperlink is None for cell in cells)
    # openpyxl returns the escape of a literal "_x0041_" as it is in the file.
    assert [cell.value for cell in cells] == [*texts[:-1], "_x005F_x0041_"]


def test_xlsx_has_the_results_first_and_then_the_about_sheet() -> None:
    table = pa.table({"author_id": ["a1"]})

    workbook = load_workbook(xlsx(table, about=[("Analysis", "example"), ("Note", "=x")]))

    assert workbook.sheetnames == ["Results", "About"]
    rows = list(workbook["About"].iter_rows(values_only=True))
    assert rows == [("Analysis", "example"), ("Note", "=x")]


def _unread() -> Iterator[pa.Table]:
    raise AssertionError("a table was read")
    yield


@pytest.mark.parametrize(
    ("columns", "num_rows"),
    [(1, export.MAX_XLSX_ROWS), (5, 1_000_001)],
    ids=["rows", "cells"],
)
def test_xlsx_over_a_limit_fails_before_any_row_is_read(columns: int, num_rows: int) -> None:
    schema = pa.schema([(f"c{index}", pa.int8()) for index in range(columns)])

    with pytest.raises(NotExportableToExcelError, match="Download it as CSV instead") as raised:
        build_xlsx(schema, _unread(), num_rows, [])

    assert raised.value.status_code == 422
    assert raised.value.details == {
        "rows": num_rows,
        "columns": columns,
        "max_rows": 1_048_575,
        "max_cells": 5_000_000,
    }


@pytest.mark.parametrize(
    ("columns", "num_rows"), [(1, export.MAX_XLSX_ROWS - 1), (5, 1_000_000)], ids=["rows", "cells"]
)
def test_xlsx_at_a_limit_is_allowed(columns: int, num_rows: int) -> None:
    schema = pa.schema([(f"c{index}", pa.int8()) for index in range(columns)])

    # The stated count is what is checked, so no table of that size is needed.
    assert build_xlsx(schema, [], num_rows, [])


@pytest.mark.parametrize(
    "text", ["x" * 32_768, "👋" * 16_384], ids=["characters", "surrogate pairs"]
)
def test_xlsx_refuses_a_text_longer_than_a_cell_instead_of_truncating_it(
    text: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(export.tempfile, "tempdir", str(tmp_path))
    table = pa.table({"n": [1, 2], "text": ["short", text]})

    with pytest.raises(NotExportableToExcelError, match="Download it as CSV instead") as raised:
        xlsx(table)

    assert raised.value.details == {
        "sheet": "Results",
        "row": 3,
        "column": 2,
        "max_cell_length": 32_767,
    }
    assert not [path for path in tmp_path.iterdir() if path.is_dir()]


def test_xlsx_refuses_a_long_about_value_before_any_row_is_read() -> None:
    schema = pa.schema([("author_id", pa.string())])

    with pytest.raises(NotExportableToExcelError, match="column 2 of the About sheet"):
        build_xlsx(schema, _unread(), 1, [("Parameters", "x" * 32_768)])


def test_xlsx_with_more_text_than_a_workbook_holds_points_to_the_csv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The real limit needs a sheet of about 2 GB.
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", 10_000)
    table = pa.table({"text": ["x" * 30_000]})

    with pytest.raises(NotExportableToExcelError, match="too much text") as raised:
        xlsx(table)

    assert raised.value.details == {"rows": 1, "columns": 1}


def test_xlsx_keeps_the_longest_text_a_cell_can_hold() -> None:
    text = "x" * 32_767

    assert xlsx_rows(pa.table({"text": [text]}))[1:] == [(text,)]


def test_a_streamed_file_is_read_in_chunks_and_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export, "_FILE_CHUNK_BYTES", 4)
    file = io.BytesIO(b"0123456789")

    assert list(iter_file(file)) == [b"0123", b"4567", b"89"]
    assert file.closed


def test_a_large_run_streams_as_csv_without_being_loaded_whole(tmp_path: Path) -> None:
    batches, rows_per_batch = 40, 5_000
    metadata = RunMetadata(
        dataset_id="d", batch_unit="POST", batch_size=rows_per_batch, processor_id="example@1"
    )
    store = ParquetResultStore(tmp_path, metadata)
    for index in range(batches):
        authors = [f"author-{index}-{row}" for row in range(rows_per_batch)]
        table = pa.table({"author_id": authors, "score": [0.5] * rows_per_batch})
        store.save(BatchResult(index=index, table=table))
    results = StoredResults(tmp_path)
    del table
    before = pa.total_allocated_bytes()

    lines = 0
    most_allocated = 0
    tables = (add_population(table, {}) for table in results.iter_tables())
    for chunk in iter_csv(add_population(results.schema.empty_table(), {}).schema, tables):
        lines += chunk.count(b"\n")
        most_allocated = max(most_allocated, pa.total_allocated_bytes() - before)

    assert lines == batches * rows_per_batch + 1
    whole_run = sum(table.nbytes for table in results.iter_tables())
    assert most_allocated < whole_run / 10
