import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { FileUpload, type FileUploadProps } from "./FileUpload";

function csv(name: string, size?: number) {
  const file = new File(["author_id,username\n"], name, { type: "text/csv" });
  if (size !== undefined) Object.defineProperty(file, "size", { value: size });
  return file;
}

function renderUpload(props: Partial<FileUploadProps> = {}) {
  const onFileChange = vi.fn();
  render(
    <ThemeProvider theme={theme}>
      <FileUpload label="Authors CSV" file={null} onFileChange={onFileChange} {...props} />
    </ThemeProvider>,
  );
  return { onFileChange, input: screen.getByLabelText<HTMLInputElement>("Authors CSV") };
}

test("an empty upload says how to add a file and what is accepted", () => {
  renderUpload();

  expect(screen.getByText("Drag a CSV file here, or browse")).toBeTruthy();
  expect(screen.getByText("CSV, up to 10 GB")).toBeTruthy();
});

test("browsing for a CSV passes it to onFileChange", async () => {
  const { onFileChange, input } = renderUpload();
  const file = csv("authors.csv");

  await userEvent.upload(input, file);

  expect(onFileChange).toHaveBeenCalledWith(file);
});

test("dropping a file that isn't a CSV shows an error and passes nothing on", () => {
  const { onFileChange } = renderUpload();
  const zone = screen.getByText("Drag a CSV file here, or browse");

  fireEvent.drop(zone, { dataTransfer: { files: [new File(["x"], "notes.txt")] } });

  expect(screen.getByRole("alert").textContent).toBe("This file isn't a CSV. Choose a .csv file.");
  expect(onFileChange).not.toHaveBeenCalled();
});

test("a CSV larger than 10 GB shows an error and passes nothing on", () => {
  const { onFileChange, input } = renderUpload();

  fireEvent.change(input, { target: { files: [csv("posts.csv", 11 * 1000 ** 3)] } });

  expect(screen.getByRole("alert").textContent).toBe(
    "This file is larger than 10 GB. Choose a smaller file.",
  );
  expect(onFileChange).not.toHaveBeenCalled();
});

test("dragging a file over the box asks to drop it", () => {
  renderUpload();

  fireEvent.dragOver(screen.getByText("Drag a CSV file here, or browse"));

  expect(screen.getByText("Drop the file to upload")).toBeTruthy();
});

test("a chosen file shows its name and size", () => {
  renderUpload({ file: csv("authors.csv", 1_200_000) });

  expect(screen.getByText("authors.csv")).toBeTruthy();
  expect(screen.getByText("1.2 MB")).toBeTruthy();
});

test("while uploading it shows how much was sent and a progress bar", () => {
  renderUpload({ file: csv("posts.csv", 1_200_000_000), uploadedBytes: 740_000_000 });

  expect(screen.getByText("740 MB of 1.2 GB")).toBeTruthy();
  const bar = screen.getByRole("progressbar", { name: "Uploading posts.csv" });
  expect(bar.getAttribute("aria-valuenow")).toBe("62");
});

test("an error from outside, such as the server, is shown in place of the file", () => {
  renderUpload({
    file: csv("authors.csv"),
    error: "Couldn't read authors.csv as CSV. Check that it has a header row.",
  });

  expect(screen.getByRole("alert").textContent).toBe(
    "Couldn't read authors.csv as CSV. Check that it has a header row.",
  );
  expect(screen.getByLabelText("Authors CSV").getAttribute("aria-invalid")).toBe("true");
});

test.each([
  [999_600, "1.0 MB"],
  [9_960_000, "10 MB"],
  [740_000_000, "740 MB"],
])("a size near a unit boundary is shown in the kit's format: %i bytes is %s", (size, text) => {
  renderUpload({ file: csv("posts.csv", size) });

  expect(screen.getByText(text)).toBeTruthy();
});

test("the error message is linked to the input, so a screen reader reads the reason", () => {
  const { input } = renderUpload({ error: "Couldn't read authors.csv as CSV." });

  expect(input.getAttribute("aria-describedby")).toBe(screen.getByRole("alert").id);
});

test("a new error from the page replaces the component's own error", () => {
  const onFileChange = vi.fn();
  const { rerender } = render(
    <ThemeProvider theme={theme}>
      <FileUpload label="Authors CSV" file={null} onFileChange={onFileChange} />
    </ThemeProvider>,
  );
  fireEvent.drop(screen.getByText("Drag a CSV file here, or browse"), {
    dataTransfer: { files: [new File(["x"], "notes.txt")] },
  });

  rerender(
    <ThemeProvider theme={theme}>
      <FileUpload
        label="Authors CSV"
        file={null}
        onFileChange={onFileChange}
        error="The server is not responding. Try again."
      />
    </ThemeProvider>,
  );

  expect(screen.getByRole("alert").textContent).toBe("The server is not responding. Try again.");
});

test("while uploading, another file can't be dropped or chosen", () => {
  const { onFileChange, input } = renderUpload({
    file: csv("posts.csv", 1_200_000_000),
    uploadedBytes: 740_000_000,
  });

  fireEvent.drop(screen.getByText("posts.csv"), {
    dataTransfer: { files: [csv("authors.csv")] },
  });

  expect(onFileChange).not.toHaveBeenCalled();
  expect(input.disabled).toBe(true);
});
