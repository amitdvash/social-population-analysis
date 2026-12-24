// Enough for any header row; the rest of a file of up to 10 GB is never read.
const HEADER_BYTES = 64 * 1024;

/**
 * The column names in a CSV's first row, read in the browser so the mapping step can list
 * them before anything is uploaded. Empty when the file has no header row.
 */
export async function readCsvHeader(file: File): Promise<string[]> {
  // text() decodes as UTF-8, which already drops a byte order mark.
  const start = await file.slice(0, HEADER_BYTES).text();
  const columns: string[] = [];
  let column = "";
  let isQuoted = false;
  for (let index = 0; index < start.length; index += 1) {
    const char = start[index];
    if (isQuoted) {
      if (char === '"' && start[index + 1] === '"') {
        column += '"';
        index += 1;
      } else if (char === '"') {
        isQuoted = false;
      } else {
        column += char;
      }
    } else if (char === '"') {
      isQuoted = true;
    } else if (char === ",") {
      columns.push(column.trim());
      column = "";
    } else if (char === "\n" || char === "\r") {
      break;
    } else {
      column += char;
    }
  }
  columns.push(column.trim());
  return columns.filter((name) => name !== "");
}
