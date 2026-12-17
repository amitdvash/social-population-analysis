import { screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";

import { mockElementWidths } from "../../../shared/mockElementWidths";
import { expectAccessible } from "../../../test/expectAccessible";
import { renderWithProviders } from "../../../test/renderWithProviders";
import { getDatasetStats, listDatasets, type DatasetOut, type DatasetStats } from "../api";
import { DatasetPage } from "./DatasetPage";

vi.mock("../api");

const dataset: DatasetOut = {
  id: 4,
  project_id: 7,
  name: "covid_healthcare_workers",
  uploaded_by: { user_id: 1, full_name: "Noa Tal" },
  created_at: "2026-11-20T10:00:00Z",
  report: {
    authors_read: 4142,
    authors_kept: 4120,
    posts_read: 828334,
    posts_kept: 812430,
    rejected_authors: { missing_author_id: 22 },
    rejected_posts: { empty_text: 15000, duplicate_id: 904 },
    population_counts: { Nurses: 1769, Doctors: 2310 },
    authors_without_population: 41,
  },
};

const stats: DatasetStats = {
  period: "month",
  posts_over_time: [
    {
      start: "2020-01-01",
      posts_by_population: [
        { population: "Doctors", posts: 5000 },
        { population: "Nurses", posts: 4800 },
      ],
    },
    { start: "2020-02-01", posts_by_population: [{ population: "Doctors", posts: 6000 }] },
  ],
  posts_per_author: [
    { min_posts: 1, max_posts: 10, authors: 620 },
    { min_posts: 11, max_posts: 50, authors: 1310 },
  ],
};

function renderPage() {
  return renderWithProviders(<DatasetPage />, {
    url: "/projects/7/datasets/4",
    path: "projects/:projectId/datasets/:datasetId",
  });
}

const chart = (name: string) =>
  Array.from(screen.getByRole("list", { name }).querySelectorAll("[role=listitem]")).map((bar) =>
    bar.getAttribute("aria-label"),
  );

beforeEach(() => {
  mockElementWidths(() => 0);
  vi.mocked(listDatasets).mockReset();
  vi.mocked(getDatasetStats).mockReset();
});

test("shows the dataset's cards and its three charts, split by population", async () => {
  vi.mocked(listDatasets).mockResolvedValue([dataset]);
  vi.mocked(getDatasetStats).mockResolvedValue(stats);
  renderPage();

  expect(
    await screen.findByRole("heading", { level: 1, name: "covid_healthcare_workers" }),
  ).toBeTruthy();
  expect(screen.getByText("Uploaded 20 Nov 2026 by Noa Tal")).toBeTruthy();
  expect(await screen.findByText("22 rejected on upload")).toBeTruthy();
  expect(screen.getByText("15,904 rejected on upload")).toBeTruthy();
  expect(screen.getByText("2 months")).toBeTruthy();
  expect(screen.getByText("Jan 2020 – Feb 2020")).toBeTruthy();
  expect(screen.getByText("197.2")).toBeTruthy();
  expect(chart("Posts per month")).toEqual([
    "Jan 2020: Doctors 5,000, Nurses 4,800, No population 0",
    "Feb 2020: Doctors 6,000, Nurses 0, No population 0",
  ]);
  expect(chart("Authors by number of posts")).toEqual(["1–10: 620", "11–50: 1,310"]);
  expect(chart("Authors per population")).toEqual([
    "Doctors: 2,310",
    "Nurses: 1,769",
    "No population: 41",
  ]);
  expect(getDatasetStats).toHaveBeenCalledWith(7, 4);
});

test("the average posts per author has a thousands separator, like the other cards", async () => {
  vi.mocked(listDatasets).mockResolvedValue([
    { ...dataset, report: { ...dataset.report, posts_kept: 1_234_500, authors_kept: 1_000 } },
  ]);
  vi.mocked(getDatasetStats).mockResolvedValue(stats);
  renderPage();

  expect(await screen.findByText("1,234.5")).toBeTruthy();
});

test("a dataset without a population column has no population chart", async () => {
  vi.mocked(listDatasets).mockResolvedValue([
    {
      ...dataset,
      report: { ...dataset.report, population_counts: null, authors_without_population: null },
    },
  ]);
  vi.mocked(getDatasetStats).mockResolvedValue(stats);
  renderPage();

  expect(await screen.findByRole("list", { name: "Posts per month" })).toBeTruthy();
  expect(chart("Posts per month")).toEqual(["Jan 2020: 9,800", "Feb 2020: 6,000"]);
  expect(screen.queryByRole("list", { name: "Authors per population" })).toBeNull();
});

test("a dataset of another project says it isn't in this project", async () => {
  vi.mocked(listDatasets).mockResolvedValue([]);
  vi.mocked(getDatasetStats).mockRejectedValue(new Error("404"));
  renderPage();

  expect(await screen.findByText("This dataset isn't in this project")).toBeTruthy();
});

test("charts that fail to load say so, under the dataset's header", async () => {
  vi.mocked(listDatasets).mockResolvedValue([dataset]);
  vi.mocked(getDatasetStats).mockRejectedValue(new Error("500"));
  renderPage();

  expect(
    await screen.findByText("The charts didn't load. Check your connection and try again."),
  ).toBeTruthy();
  expect(screen.getByRole("heading", { level: 1, name: "covid_healthcare_workers" })).toBeTruthy();
});

test("the dataset page passes the accessibility check", async () => {
  vi.mocked(listDatasets).mockResolvedValue([dataset]);
  vi.mocked(getDatasetStats).mockResolvedValue(stats);
  const { container } = renderPage();
  await screen.findByRole("list", { name: "Authors per population" });

  await expectAccessible(container);
});
