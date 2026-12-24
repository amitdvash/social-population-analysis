import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { mockElementWidths } from "../../../shared/mockElementWidths";
import { expectAccessible } from "../../../test/expectAccessible";
import { renderWithProviders } from "../../../test/renderWithProviders";
import { getDatasetStats, listDatasets, type DatasetOut, type DatasetStats } from "../api";
import { StatisticsPage } from "./StatisticsPage";

vi.mock("../api");

function aDataset(id: number, name: string, authors: number): DatasetOut {
  return {
    id,
    project_id: 7,
    name,
    uploaded_by: { user_id: 1, full_name: "Noa Tal" },
    created_at: "2026-11-20T10:00:00Z",
    report: {
      authors_read: authors,
      authors_kept: authors,
      posts_read: authors * 10,
      posts_kept: authors * 10,
      rejected_authors: {},
      rejected_posts: {},
      population_counts: null,
      authors_without_population: null,
    },
  };
}

const newest = aDataset(5, "pandora_v1", 1500);
const older = aDataset(4, "covid_healthcare_workers", 4120);

const stats: DatasetStats = {
  period: "month",
  posts_over_time: [
    { start: "2020-01-01", posts_by_population: [{ population: null, posts: 9800 }] },
  ],
  posts_per_author: [{ min_posts: 1, max_posts: 10, authors: 620 }],
};

function Address() {
  const { pathname, search } = useLocation();
  return <output>{pathname + search}</output>;
}

function renderPage(search = "") {
  return renderWithProviders(
    <>
      <StatisticsPage />
      <Address />
    </>,
    { url: `/projects/7${search}`, path: "projects/:projectId" },
  );
}

const picker = () => screen.findByRole("combobox", { name: "Dataset" });

beforeEach(() => {
  mockElementWidths(() => 0);
  vi.mocked(listDatasets).mockReset().mockResolvedValue([newest, older]);
  vi.mocked(getDatasetStats).mockReset().mockResolvedValue(stats);
});

test("opens on the newest dataset, with its cards and charts", async () => {
  renderPage();

  expect((await picker()).textContent).toBe("pandora_v1");
  expect(await screen.findByText("1,500")).toBeTruthy();
  expect(screen.getByRole("list", { name: "Posts per month" })).toBeTruthy();
  expect(screen.getByRole("list", { name: "Authors by number of posts" })).toBeTruthy();
  expect(getDatasetStats).toHaveBeenCalledWith(7, 5);
});

test("choosing another dataset shows its statistics and keeps it in the address", async () => {
  renderPage();

  await userEvent.click(await picker());
  await userEvent.click(screen.getByRole("option", { name: "covid_healthcare_workers" }));

  expect(await screen.findByText("4,120")).toBeTruthy();
  expect(screen.queryByText("1,500")).toBeNull();
  expect(getDatasetStats).toHaveBeenLastCalledWith(7, 4);
  expect(screen.getByText("/projects/7?dataset=4")).toBeTruthy();
});

test("an address with a dataset opens on it", async () => {
  renderPage("?dataset=4");

  expect((await picker()).textContent).toBe("covid_healthcare_workers");
  expect(await screen.findByText("4,120")).toBeTruthy();
});

test("an address with a dataset that isn't in the project says so, and another can be chosen", async () => {
  renderPage("?dataset=99");

  expect(await screen.findByText("This dataset isn't in this project")).toBeTruthy();
  expect(getDatasetStats).not.toHaveBeenCalled();

  await userEvent.click(await picker());
  await userEvent.click(screen.getByRole("option", { name: "pandora_v1" }));
  expect(await screen.findByText("1,500")).toBeTruthy();
});

test("a project with no datasets offers to upload one", async () => {
  vi.mocked(listDatasets).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("No datasets yet")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Upload dataset" }).getAttribute("href")).toBe(
    "/projects/7/datasets/upload",
  );
  expect(getDatasetStats).not.toHaveBeenCalled();
});

test("charts that fail to load say so, and another dataset can still be chosen", async () => {
  vi.mocked(getDatasetStats).mockRejectedValue(new Error("500"));
  renderPage();

  expect(
    await screen.findByText("The charts didn't load. Check your connection and try again."),
  ).toBeTruthy();
  expect(await picker()).toBeTruthy();
});

test("the statistics page passes the accessibility check", async () => {
  const { container } = renderPage();
  await screen.findByRole("list", { name: "Posts per month" });

  await expectAccessible(container);
});
