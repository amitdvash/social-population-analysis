"""Writes any Arrow tables as a CSV stream or an Excel workbook."""

import base64
import json
import math
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from enum import StrEnum
from functools import partial
from itertools import chain, islice
from typing import IO, Any

import pyarrow as pa
import pyarrow.compute as pc
from fastapi.responses import StreamingResponse
from pyarrow import csv
from xlsxwriter import Workbook
from xlsxwriter.worksheet import Worksheet

from src.shared.exceptions import NotExportableToExcelError

# Excel's own limit, header row included.
MAX_XLSX_ROWS = 1_048_576
# Our limits on rows x columns, and on the characters of text in the whole workbook. The
# workbook is built completely before the first byte is sent, so the time and disk space of a
# request grow with both. At both limits (2M cells of 49 random letters each) one build took
# 28 s and 460 MB of temporary files on a laptop. They bound the work of one request. They do
# NOT guarantee that the workbook is ready within nginx's 60 s proxy timeout, which was not
# measured on the server.
MAX_XLSX_CELLS = 2_000_000
MAX_XLSX_CHARACTERS = 100_000_000
# Excel's own limit on the text of one cell, in UTF-16 units.
MAX_XLSX_CELL_LENGTH = 32_767
# Excel numbers are doubles, which are exact for integers only up to here.
_MAX_EXACT_INTEGER = 2**53
_FILE_CHUNK_BYTES = 1024 * 1024


class ExportFormat(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"

    @property
    def media_type(self) -> str:
        if self is ExportFormat.CSV:
            return "text/csv"
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def download_responses(description: str) -> dict[int | str, dict[str, Any]]:
    """Return the OpenAPI ``responses`` of an endpoint that sends a file in either format."""
    return {
        200: {
            "description": description,
            "content": {
                ExportFormat.CSV.media_type: {"schema": {"type": "string"}},
                ExportFormat.XLSX.media_type: {"schema": {"type": "string", "format": "binary"}},
            },
        }
    }


def file_response(
    filename: str, content: Iterator[bytes], export_format: ExportFormat
) -> StreamingResponse:
    """Return a response that sends the content as a file to save under filename."""
    return StreamingResponse(
        content,
        media_type=export_format.media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def add_population(table: pa.Table, populations: Mapping[str, str]) -> pa.Table:
    """Append a ``population`` column by the table's ``author_id``; null for an author without one.

    Args:
        populations: ``author_id`` to population, as ``ParquetDAO.read_populations`` returns it.
    """
    # A dict, not pc.index_in: that rebuilds its hash table of all authors on every call,
    # about 0.2 s per batch for a million authors.
    values = [populations.get(author_id) for author_id in table["author_id"].to_pylist()]
    return table.append_column("population", pa.array(values, pa.string()))


def iter_csv(schema: pa.Schema, tables: Iterable[pa.Table]) -> Iterator[bytes]:
    """Return a UTF-8 CSV file: the header, then one chunk per table, read only when needed.

    Values are written as stored, so text that a spreadsheet would run as a formula is not
    changed (docs/requirements/jobs.md). A null is an empty field and an empty string is
    ``""``. See ``_to_plain`` for nested and binary columns.
    """
    # Not a generator, so a column that cannot be written fails here, before any chunk is sent.
    header = _csv_bytes(schema.empty_table(), include_header=True)
    return chain([header], (_csv_bytes(table, include_header=False) for table in tables))


def build_xlsx(
    schema: pa.Schema,
    tables: Iterable[pa.Table],
    num_rows: int,
    about: Sequence[tuple[str, str]],
) -> IO[bytes]:
    """Write a workbook with a Results and an About sheet to an anonymous temporary file.

    Booleans and numbers are native cells. Everything else is text, never a formula or a
    link, and so are the numbers Excel cannot hold: NaN, infinity and integers over 2^53.

    Args:
        num_rows: Rows in all tables together, checked against the limits before any is read.
        about: The label and value of each row of the About sheet.

    Returns:
        The file, at its start; closing it deletes it.

    Raises:
        NotExportableToExcelError: The table is over a limit, or a text does not fit in a cell.
    """
    _check_xlsx_limits(num_rows, len(schema))
    file = tempfile.TemporaryFile()  # noqa: SIM115 - returned open
    # xlsxwriter leaves its own temporary files behind if writing fails, so they get a
    # directory that is always deleted.
    with (
        tempfile.TemporaryDirectory() as scratch_dir,
        Workbook(file, {"constant_memory": True, "tmpdir": scratch_dir}) as workbook,
    ):
        results_sheet = workbook.add_worksheet("Results")
        about_sheet = workbook.add_worksheet("About")
        num_characters = 0
        # About first, so a value of it that does not fit fails before the long part.
        for sheet, rows in ((about_sheet, about), (results_sheet, _iter_rows(schema, tables))):
            for row_index, row in enumerate(rows):
                num_characters += _write_row(sheet, row_index, row)
                if num_characters > MAX_XLSX_CHARACTERS:
                    raise NotExportableToExcelError(
                        "The table is too large for Excel: it holds more than "
                        f"{MAX_XLSX_CHARACTERS:,} characters of text.",
                        details={
                            "rows": num_rows,
                            "columns": len(schema),
                            "max_characters": MAX_XLSX_CHARACTERS,
                        },
                    )
    file.seek(0)
    return file


def iter_file(file: IO[bytes]) -> Iterator[bytes]:
    """Yield the file in chunks and close it."""
    with file:
        while chunk := file.read(_FILE_CHUNK_BYTES):
            yield chunk


def _iter_rows(schema: pa.Schema, tables: Iterable[pa.Table]) -> Iterator[Sequence[Any]]:
    yield schema.names
    for table in tables:
        columns = [_to_plain(column.combine_chunks()).to_pylist() for column in table.columns]
        yield from zip(*columns, strict=True)


def _csv_bytes(table: pa.Table, *, include_header: bool) -> bytes:
    plain = pa.table(
        [_to_plain(column.combine_chunks()) for column in table.columns], names=table.column_names
    )
    sink = pa.BufferOutputStream()
    csv.write_csv(plain, sink, csv.WriteOptions(include_header=include_header))
    return sink.getvalue().to_pybytes()


def _to_plain(column: pa.Array) -> pa.Array:
    """Return the column as booleans, numbers or text, the types both formats can write.

    Nested values become JSON (NaN and infinity as ``NaN`` and ``Infinity``, as Python's
    json reads them), binary values base64, and any other type Arrow's own text form.
    """
    if isinstance(column, pa.DictionaryArray):
        column = column.dictionary_decode()
    if isinstance(column, pa.ExtensionArray):
        column = column.storage
    types = pa.types
    kind = column.type
    if types.is_float16(kind) or types.is_float32(kind):
        # Through the shortest text that identifies the value: a plain cast to a double, which
        # to_pylist does, turns a stored 0.1 into 0.10000000149011612.
        return column.cast(pa.string()).cast(pa.float64())
    if types.is_boolean(kind) or types.is_integer(kind) or types.is_floating(kind):
        return column
    if types.is_nested(kind):
        return _map_to_text(partial(json.dumps, ensure_ascii=False), _to_json_values(column))
    if (
        types.is_binary(kind)
        or types.is_large_binary(kind)
        or types.is_binary_view(kind)
        or types.is_fixed_size_binary(kind)
    ):
        return _map_to_text(lambda value: base64.b64encode(value).decode(), column.to_pylist())
    return column.cast(pa.string())


def _map_to_text(to_text: Callable[[Any], str], values: list[Any]) -> pa.Array:
    return pa.array([None if value is None else to_text(value) for value in values], pa.string())


def _to_json_values(column: pa.Array) -> list[Any]:
    kind = column.type
    if not pa.types.is_nested(kind):
        return _to_plain(column).to_pylist()
    if pa.types.is_struct(kind):
        children = [_to_json_values(child) for child in column.flatten()]
        rows = zip(*children, strict=True)
        return [
            dict(zip(kind.names, row, strict=True)) if valid else None
            for row, valid in zip(rows, column.is_valid().to_pylist(), strict=True)
        ]
    if pa.types.is_map(kind):
        # As a list of entries: JSON object keys would have to be text, and unique.
        entry = pa.struct([("key", kind.key_type), ("value", kind.item_type)])
        return _to_json_values(column.cast(pa.list_(entry)))
    items = iter(_to_json_values(column.flatten()))
    lengths = pc.list_value_length(column).to_pylist()
    return [None if length is None else list(islice(items, length)) for length in lengths]


def _check_xlsx_limits(num_rows: int, num_columns: int) -> None:
    if num_rows + 1 > MAX_XLSX_ROWS or num_rows * num_columns > MAX_XLSX_CELLS:
        raise NotExportableToExcelError(
            f"The table is too large for Excel: {num_rows:,} rows and {num_columns:,} columns.",
            details={
                "rows": num_rows,
                "columns": num_columns,
                "max_rows": MAX_XLSX_ROWS - 1,
                "max_cells": MAX_XLSX_CELLS,
            },
        )


def _write_row(sheet: Worksheet, row_index: int, values: Iterable[Any]) -> int:
    """Write one row and return how many characters of text it holds."""
    num_characters = 0
    for column_index, value in enumerate(values):
        if value is None:
            continue
        if isinstance(value, bool):
            sheet.write_boolean(row_index, column_index, value)
            continue
        if (isinstance(value, int) and abs(value) <= _MAX_EXACT_INTEGER) or (
            isinstance(value, float) and math.isfinite(value)
        ):
            sheet.write_number(row_index, column_index, value)
            continue
        text = str(value)
        num_characters += len(text)
        # write_string truncates a text that is too long and reports it only in its result.
        if sheet.write_string(row_index, column_index, text) != 0:
            raise NotExportableToExcelError(
                f"Row {row_index + 1}, column {column_index + 1} of the {sheet.get_name()} sheet "
                f"holds a text longer than an Excel cell can ({MAX_XLSX_CELL_LENGTH:,} "
                "characters).",
                details={
                    "sheet": sheet.get_name(),
                    "row": row_index + 1,
                    "column": column_index + 1,
                    "max_cell_length": MAX_XLSX_CELL_LENGTH,
                },
            )
    return num_characters
