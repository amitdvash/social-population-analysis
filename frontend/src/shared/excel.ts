// backend/src/shared/export.py: an Excel file holds up to MAX_XLSX_CELLS cells (rows x
// columns) and, with its header row, MAX_XLSX_ROWS rows.
export const MAX_XLSX_CELLS = 2_000_000;
const MAX_XLSX_ROWS = 1_048_576;

/** Whether the backend can write a file with `rows` rows and `columns` columns as Excel. */
export const fitsRowsAndCells = (rows: number, columns: number) =>
  rows + 1 <= MAX_XLSX_ROWS && rows * columns <= MAX_XLSX_CELLS;
