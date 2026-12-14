import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, Route } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { ApiError } from "../../../api/client";
import { uploadDataset, type DatasetOut } from "../api";
import { expectAccessible } from "../../../test/expectAccessible";
import { renderWithProviders } from "../../../test/renderWithProviders";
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
    population_counts: null,
    authors_without_population: null,
  },
};

const cellTexts = (rowHeader: string) =>
  within(screen.getByRole("gridcell", { name: rowHeader }).closest("[role=row]") as HTMLElement)
    .getAllByRole("gridcell")
    .map((cell) => cell.textContent);

function renderPage() {
  return renderWithProviders(<UploadDatasetPage />, {
    url: "/projects/1/datasets/upload",
    path: "/projects/:projectId/datasets/upload",
    routes: <Route path="/projects/:projectId/datasets" element={<h1>Datasets list</h1>} />,
  });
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

  expect(uploadDataset).toHaveBeenCalledWith(
    1,
    {
      name: "pandora_v1",
      authorsFile: AUTHORS,
      postsFile: POSTS,
      mapping: {
        authors: {
          author_id: "author_id",
          username: "username",
          population: null,
          metadata_columns: [],
        },
        posts: {
          post_id: "post_id",
          author_id: "author_id",
          text: "text",
          created_at: "created_utc",
          lang: "lang",
          metadata_columns: ["subreddit"],
        },
      },
    },
    expect.any(Function),
  );
  expect(await screen.findByText("Done · 145,488 rows rejected")).toBeTruthy();
  expect(screen.getByText("99.8% of authors read")).toBeTruthy();
  expect(cellTexts("Duplicate id")).toEqual(["Duplicate id", "12", "—"]);
  expect(screen.queryByText("Authors per population")).toBeNull();
  expect(screen.queryByRole("button", { name: "Back" })).toBeNull();

  await userEvent.click(button("Done"));

  expect(screen.getByRole("heading", { name: "Datasets list" })).toBeTruthy();
});

test("leaving the page during the upload keeps it going, and a toast says when it's done", async () => {
  let finish: (dataset: DatasetOut) => void = () => undefined;
  vi.mocked(uploadDataset).mockReturnValue(new Promise((resolve) => (finish = resolve)));
  renderWithProviders(
    <>
      <Link to="/projects/1/runs">Runs</Link>
      <UploadDatasetPage />
    </>,
    {
      url: "/projects/1/datasets/upload",
      path: "/projects/:projectId/datasets/upload",
      routes: <Route path="/projects/:projectId/runs" element={<h1>Runs</h1>} />,
    },
  );
  await chooseFiles();
  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
  await userEvent.click(button("Next"));
  await choose("Timestamp", "created_utc");
  await userEvent.click(button("Upload dataset"));

  await userEvent.click(screen.getByRole("link", { name: "Runs" }));
  await act(async () => finish(dataset));

  expect(screen.getByRole("heading", { name: "Runs" })).toBeTruthy();
  expect(
    await screen.findByText("Dataset pandora_v1 uploaded. 3,104,552 posts kept."),
  ).toBeTruthy();
});

test("Select all keeps every extra column", async () => {
  renderPage();
  await chooseFiles();
  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
  await userEvent.click(button("Next"));
  await choose("Timestamp", "created_utc");
  await userEvent.click(screen.getAllByRole("button", { name: "Select all" })[0]);
  await userEvent.click(button("Upload dataset"));

  expect(vi.mocked(uploadDataset).mock.calls[0][1].mapping.authors.metadata_columns).toEqual([
    "country",
    "mbti",
  ]);
});

test("a population column is sent, leaves the extra columns, and the report counts its authors", async () => {
  vi.mocked(uploadDataset).mockResolvedValue({
    ...dataset,
    report: {
      ...dataset.report,
      population_counts: { nurse: 3906, doctor: 6120 },
      authors_without_population: 262,
    },
  });
  renderPage();
  await chooseFiles();
  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
  await userEvent.click(button("Next"));
  await choose("Timestamp", "created_utc");
  await choose("Population (optional)", "country");

  expect(screen.queryByLabelText("country")).toBeNull();

  await userEvent.click(button("Upload dataset"));

  expect(vi.mocked(uploadDataset).mock.calls[0][1].mapping.authors.population).toBe("country");
  expect(await screen.findByText("Authors per population")).toBeTruthy();
  expect(cellTexts("doctor")).toEqual(["doctor", "6,120", "59.5%"]);
  expect(cellTexts("nurse")).toEqual(["nurse", "3,906", "38.0%"]);
  expect(cellTexts("No population")).toEqual(["No population", "262", "2.5%"]);
});

async function uploadWithTimestamp() {
  renderPage();
  await chooseFiles();
  await vi.waitFor(() => expect(button("Next").disabled).toBe(false));
  await userEvent.click(button("Next"));
  await choose("Timestamp", "created_utc");
  await userEvent.click(button("Upload dataset"));
}

test("a name the project already uses shows the API's message, and Back lets you change it", async () => {
  vi.mocked(uploadDataset).mockRejectedValue(
    new ApiError(409, {
      code: "dataset_name_taken",
      message: "This project already has a dataset with this name.",
    }),
  );
  await uploadWithTimestamp();

  expect(
    await screen.findByText(
      "This project already has a dataset with this name. Nothing was saved.",
    ),
  ).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  expect(button("Upload dataset").disabled).toBe(true);
  await userEvent.click(button("Back"));
  expect(screen.getByLabelText("Dataset name")).toBeTruthy();
});

test("files over nginx's 10 GB limit say so", async () => {
  vi.mocked(uploadDataset).mockRejectedValue(
    new ApiError(413, { code: "http_error", message: "Request failed with status 413." }),
  );
  await uploadWithTimestamp();

  expect(
    await screen.findByText("The two files together are larger than 10 GB. Nothing was saved."),
  ).toBeTruthy();
});

test.each([
  [
    "a server error",
    new ApiError(500, { code: "internal_error", message: "Internal server error." }),
  ],
  ["an ended session", new ApiError(401, { code: "not_authenticated", message: "Not logged in." })],
])("%s keeps the generic message and Try again", async (_case, error) => {
  vi.mocked(uploadDataset).mockRejectedValue(error);
  await uploadWithTimestamp();

  expect(
    await screen.findByText("Nothing was saved. Try again; if it keeps failing, tell the team."),
  ).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("the first step passes the accessibility check", async () => {
  const { container } = renderPage();
  await chooseFiles();

  await expectAccessible(container);
});
