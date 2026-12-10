import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { uploadDataset, type DatasetOut } from "../api";
import { UploadDatasetPage } from "./UploadDatasetPage";

vi.mock("../api");

const csv = (name: string, content: string) => new File([content], name, { type: "text/csv" });
const AUTHORS = csv("authors.csv", "author_id,username,country,mbti\n7,dana,IL,INTJ\n");
const POSTS = csv("posts.csv", "post_id,author_id,text,created_utc,lang,subreddit,score\n");

const dataset: DatasetOut = {
  id: 4,
  project_id: 1,
  name: "pandora_v1",
  uploaded_by: { user_id: 1, full_name: "Omri" },
  created_at: "2026-12-05T10:00:00Z",
  report: {
    authors_read: 10310,
    authors_kept: 10288,
    posts_read: 3250018,
    posts_kept: 3104552,
    rejected_authors: { duplicate_id: 12, missing_author_id: 10 },
    rejected_posts: { unknown_author: 1203, missing_post_id: 144263 },
  },
};

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={["/projects/1/datasets/upload"]}>
        <Routes>
          <Route path="/projects/:projectId/datasets" element={<h1>Datasets list</h1>} />
          <Route path="/projects/:projectId/datasets/upload" element={<UploadDatasetPage />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;

async function chooseFiles(authors = AUTHORS) {
  await userEvent.type(screen.getByLabelText("Dataset name"), "pandora_v1");
  await userEvent.upload(screen.getByLabelText("Authors CSV"), authors);
  await userEvent.upload(screen.getByLabelText("Posts CSV"), POSTS);
}

async function choose(field: string, option: string) {
  await userEvent.click(screen.getByRole("combobox", { name: field }));
  await userEvent.click(screen.getByRole("option", { name: option }));
}

beforeEach(() => {
  vi.mocked(uploadDataset).mockReset();
  vi.mocked(uploadDataset).mockResolvedValue(dataset);
});

test("Next is enabled once the dataset has a name and both files are chosen", async () => {
  renderPage();
  expect(button("Next").disabled).toBe(true);

  await chooseFiles();

  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
});

test("a name with other characters says what is allowed and keeps Next disabled", async () => {
  renderPage();
  await chooseFiles();
  await userEvent.type(screen.getByLabelText("Dataset name"), " study!");

  expect(screen.getByText("Use only letters, numbers and underscores.")).toBeTruthy();
  expect(button("Next").disabled).toBe(true);
});

test("a file with no header row says so", async () => {
  renderPage();
  await chooseFiles(csv("authors.csv", ""));

  expect((await screen.findByRole("alert")).textContent).toContain("no header row");
  expect(button("Next").disabled).toBe(true);
});

test("the mapping starts on same-named columns and asks for the required ones left", async () => {
  renderPage();
  await chooseFiles();
  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
  await userEvent.click(button("Next"));

  expect(screen.getByText("Authors file · authors.csv")).toBeTruthy();
  expect(screen.getAllByRole("combobox", { name: "Author id" })[0].textContent).toBe("author_id");
  expect(screen.getByText("Choose the column that holds the timestamp.")).toBeTruthy();
  expect(button("Upload dataset").disabled).toBe(true);
  // Columns mapped to a field aren't offered as extra columns.
  expect(screen.getByLabelText("country")).toBeTruthy();
  expect(screen.queryByLabelText("username")).toBeNull();
});

test("Upload dataset sends the mapping and shows the ingestion report; Done goes back", async () => {
  renderPage();
  await chooseFiles();
  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
  await userEvent.click(button("Next"));
  await choose("Timestamp", "created_utc");
  await userEvent.click(screen.getByLabelText("subreddit"));
  await userEvent.click(button("Upload dataset"));

  expect(uploadDataset).toHaveBeenCalledWith({
    name: "pandora_v1",
    authorsFile: AUTHORS,
    postsFile: POSTS,
    mapping: {
      authors: { author_id: "author_id", username: "username", metadata_columns: [] },
      posts: {
        post_id: "post_id",
        author_id: "author_id",
        text: "text",
        created_at: "created_utc",
        lang: "lang",
        metadata_columns: ["subreddit"],
      },
    },
  });
  expect(await screen.findByText("Done · 145,488 rows rejected")).toBeTruthy();
  expect(screen.getByText("99.8% of authors read")).toBeTruthy();
  const row = screen.getByRole("gridcell", { name: "Duplicate id" }).closest("[role=row]");
  expect(
    within(row as HTMLElement)
      .getAllByRole("gridcell")
      .map((cell) => cell.textContent),
  ).toEqual(["Duplicate id", "12", "—"]);
  expect(screen.queryByRole("button", { name: "Back" })).toBeNull();

  await userEvent.click(button("Done"));

  expect(screen.getByRole("heading", { name: "Datasets list" })).toBeTruthy();
});

test("Select all keeps every extra column", async () => {
  renderPage();
  await chooseFiles();
  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
  await userEvent.click(button("Next"));
  await choose("Timestamp", "created_utc");
  await userEvent.click(screen.getAllByRole("button", { name: "Select all" })[0]);
  await userEvent.click(button("Upload dataset"));

  expect(vi.mocked(uploadDataset).mock.calls[0][0].mapping.authors.metadata_columns).toEqual([
    "country",
    "mbti",
  ]);
});
