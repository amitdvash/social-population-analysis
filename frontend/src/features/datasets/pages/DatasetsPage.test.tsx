import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { listDatasets, type Dataset } from "../api";
import { DatasetsPage } from "./DatasetsPage";

vi.mock("../api");

const datasets: Dataset[] = [
  {
    id: "1",
    name: "pandora_v1",
    authorCount: 10288,
    postCount: 3104552,
    uploadedAt: "2026-11-12",
    status: "ready",
    skippedRows: 0,
  },
  {
    id: "2",
    name: "twitter_mh",
    authorCount: 4120,
    postCount: 2410907,
    uploadedAt: "2026-11-03",
    status: "ready",
    skippedRows: 37,
  },
  {
    id: "3",
    name: "reddit_sample",
    authorCount: null,
    postCount: null,
    uploadedAt: "2026-11-14",
    status: "uploading",
    skippedRows: 0,
  },
];

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter>
        <DatasetsPage />
      </MemoryRouter>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  vi.mocked(listDatasets).mockReset();
});

test("shows each dataset's name, counts, date and status", async () => {
  vi.mocked(listDatasets).mockResolvedValue(datasets);
  renderPage();

  const row = (await screen.findByRole("gridcell", { name: "pandora_v1" })).closest("[role=row]");
  const cells = within(row as HTMLElement).getAllByRole("gridcell");
  expect(cells.map((cell) => cell.textContent)).toEqual([
    "pandora_v1",
    "10,288",
    "3,104,552",
    "12 Nov 2026",
    "Ready",
  ]);
  expect(screen.getByText("Ready · 37 skipped")).toBeTruthy();
  expect(screen.getByText("Uploading")).toBeTruthy();
});

test("shows a dash where a count isn't known yet", async () => {
  vi.mocked(listDatasets).mockResolvedValue(datasets);
  renderPage();

  const row = (await screen.findByRole("gridcell", { name: "reddit_sample" })).closest(
    "[role=row]",
  );
  const cells = within(row as HTMLElement).getAllByRole("gridcell");
  expect([cells[1].textContent, cells[2].textContent]).toEqual(["—", "—"]);
});

test("shows the loading state until the datasets arrive", () => {
  vi.mocked(listDatasets).mockReturnValue(new Promise(() => undefined));
  renderPage();

  expect(screen.getByRole("status").textContent).toContain("Loading…");
});

test("shows the empty state when there are no datasets, with no second Upload button", async () => {
  vi.mocked(listDatasets).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("No datasets yet")).toBeTruthy();
  expect(screen.getAllByRole("link", { name: "Upload dataset" })).toHaveLength(1);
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

test("the header has one Upload dataset action, which goes to the upload page", async () => {
  vi.mocked(listDatasets).mockResolvedValue(datasets);
  renderPage();

  await screen.findByRole("gridcell", { name: "pandora_v1" });
  const upload = screen.getAllByRole("link", { name: "Upload dataset" });

  expect(upload).toHaveLength(1);
  expect(upload[0].getAttribute("href")).toBe("/datasets/upload");
});

test("a late response from an earlier load doesn't replace the current one", async () => {
  let answerFirstLoad: (datasets: Dataset[]) => void = () => undefined;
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

test("a date without a time shows the same day for a viewer west of UTC", async () => {
  // The tests run in America/New_York (vite.config.ts), where midnight UTC is the day before.
  vi.mocked(listDatasets).mockResolvedValue([{ ...datasets[0], uploadedAt: "2026-11-12" }]);
  renderPage();

  expect(await screen.findByText("12 Nov 2026")).toBeTruthy();
});
