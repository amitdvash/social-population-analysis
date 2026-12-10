import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { listDatasets, type DatasetOut } from "../api";
import { DatasetsPage } from "./DatasetsPage";

vi.mock("../api");

const report = {
  authors_read: 10310,
  authors_kept: 10288,
  posts_read: 3250018,
  posts_kept: 3104552,
  rejected_authors: {},
  rejected_posts: {},
  population_counts: null,
  authors_without_population: null,
};

const datasets: DatasetOut[] = [
  {
    id: 1,
    project_id: 1,
    name: "pandora_v1",
    uploaded_by: { user_id: 1, full_name: "Omri" },
    created_at: "2026-11-12T09:15:00Z",
    report,
  },
  {
    id: 2,
    project_id: 1,
    name: "twitter_mh",
    uploaded_by: { user_id: 1, full_name: "Omri" },
    created_at: "2026-11-03T18:40:00Z",
    report: { ...report, authors_kept: 4120, posts_kept: 2410907 },
  },
];

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={["/projects/7/datasets"]}>
        <Routes>
          <Route path="projects/:projectId/datasets" element={<DatasetsPage />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  vi.mocked(listDatasets).mockReset();
});

test("shows each dataset's name, the authors and posts it kept, and when it was uploaded", async () => {
  vi.mocked(listDatasets).mockResolvedValue(datasets);
  renderPage();

  const row = (await screen.findByRole("gridcell", { name: "pandora_v1" })).closest("[role=row]");
  const cells = within(row as HTMLElement).getAllByRole("gridcell");
  expect(cells.map((cell) => cell.textContent)).toEqual([
    "pandora_v1",
    "10,288",
    "3,104,552",
    "12 Nov 2026",
  ]);
  expect(listDatasets).toHaveBeenCalledWith(7);
});

test("shows the day the dataset was uploaded in the user's own timezone", async () => {
  // The tests run in America/New_York (vite.config.ts): 04:30 UTC on the 13th is still
  // the evening of the 12th there.
  vi.mocked(listDatasets).mockResolvedValue([
    { ...datasets[0], created_at: "2026-11-13T04:30:00Z" },
  ]);
  renderPage();

  expect(await screen.findByText("12 Nov 2026")).toBeTruthy();
});

test("shows the loading state until the datasets arrive", () => {
  vi.mocked(listDatasets).mockReturnValue(new Promise(() => undefined));
  renderPage();

  expect(screen.getByRole("status").textContent).toContain("Loading…");
});

test("shows the empty state when there are no datasets", async () => {
  vi.mocked(listDatasets).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("No datasets yet")).toBeTruthy();
});

test("shows the error state, and Try again loads the datasets", async () => {
  vi.mocked(listDatasets).mockRejectedValueOnce(new Error("offline"));
  vi.mocked(listDatasets).mockResolvedValueOnce(datasets);
  renderPage();

  expect((await screen.findByRole("alert")).textContent).toContain("Couldn't load this page");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await screen.findByRole("gridcell", { name: "pandora_v1" })).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a late response from an earlier load doesn't replace the current one", async () => {
  let answerFirstLoad: (datasets: DatasetOut[]) => void = () => undefined;
  vi.mocked(listDatasets)
    .mockReturnValueOnce(new Promise((resolve) => (answerFirstLoad = resolve)))
    .mockResolvedValueOnce(datasets);
  // StrictMode runs the load twice, so the first one is stale by the time it answers.
  render(
    <StrictMode>
      <ThemeProvider theme={theme}>
        <MemoryRouter>
          <DatasetsPage />
        </MemoryRouter>
      </ThemeProvider>
    </StrictMode>,
  );

  await screen.findByRole("gridcell", { name: "pandora_v1" });
  await act(async () => answerFirstLoad([]));

  expect(screen.getByRole("gridcell", { name: "pandora_v1" })).toBeTruthy();
  expect(screen.queryByText("No datasets yet")).toBeNull();
});

test("Upload dataset opens the upload wizard", async () => {
  vi.mocked(listDatasets).mockResolvedValue(datasets);
  render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={["/projects/1/datasets"]}>
        <Routes>
          <Route path="projects/:projectId/datasets" element={<DatasetsPage />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  );

  expect(screen.getByRole("link", { name: "Upload dataset" }).getAttribute("href")).toBe(
    "/projects/1/datasets/upload",
  );
});
