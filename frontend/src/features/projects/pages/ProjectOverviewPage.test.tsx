import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { listRuns, type Run } from "../../../shared/runs";
import { renderWithProviders } from "../../../test/renderWithProviders";
import { listMembers, type Member, type Project } from "../api";
import { ProjectContext } from "../project";
import { ProjectOverviewPage } from "./ProjectOverviewPage";

vi.mock("../api", () => ({ listMembers: vi.fn() }));
vi.mock("../../../shared/datasets", () => ({ listDatasets: vi.fn() }));
// So the test of the automatic refresh doesn't wait 5 s.
vi.mock("../../../shared/runs", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../shared/runs")>()),
  listRuns: vi.fn(),
  REFRESH_MS: 20,
}));
// A second analysis, to show a new entry in the list is a new column with no page change.
vi.mock("../analyses", () => ({
  ANALYSES: [
    { jobType: "emotions", label: "Emotions", page: "emotions" },
    { jobType: "questionnaire", label: "Questionnaires", page: "questionnaires" },
  ],
}));

const project: Project = {
  id: 1,
  name: "Depression study",
  created_at: "2026-10-12T09:00:00Z",
  my_role: "member",
};

const aMember = (userId: number, fullName: string, role: Member["role"]): Member => ({
  user_id: userId,
  email: `${userId}@bgu.ac.il`,
  full_name: fullName,
  role,
  is_active: true,
  added_at: "2026-10-12T09:00:00Z",
});

const aDataset = (id: number, name: string, authors: number, posts: number): DatasetOut => ({
  id,
  project_id: 1,
  name,
  uploaded_by: { user_id: 1, full_name: "Omri" },
  created_at: "2026-12-05T10:00:00Z",
  report: {
    authors_read: authors,
    authors_kept: authors,
    posts_read: posts,
    posts_kept: posts,
    rejected_authors: {},
    rejected_posts: {},
    population_counts: null,
    authors_without_population: null,
  },
});
const covid = aDataset(2, "covid_healthcare_workers", 4125, 812430);
const pandora = aDataset(1, "pandora_v1", 10288, 3104552);

const aRun = (
  id: number,
  datasetId: number,
  status: Run["status"],
  overrides: Partial<Run> = {},
): Run => ({
  id,
  project_id: 1,
  type: "emotions",
  params: { dataset_id: datasetId },
  status,
  progress: { done: 4, total: 10 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-14T09:00:00Z",
  queued_at: "2026-12-14T09:00:00Z",
  started_at: "2026-12-14T09:01:00Z",
  finished_at: "2026-12-14T12:00:00Z",
  ...overrides,
});

function renderPage(shown: Project = project) {
  return renderWithProviders(
    <ProjectContext.Provider value={shown}>
      <ProjectOverviewPage />
    </ProjectContext.Provider>,
    {
      url: "/projects/1",
      path: "projects/:projectId",
      routes: <Route path="projects/:projectId/*" element={<h1>Another page</h1>} />,
    },
  );
}

const cellsOf = async (datasetName: string) => {
  const row = (await screen.findByText(datasetName)).closest("[role=row]") as HTMLElement;
  return within(row).getAllByRole("gridcell");
};

beforeEach(() => {
  vi.mocked(listMembers)
    .mockReset()
    .mockResolvedValue([
      aMember(1, "Noa Tal", "owner"),
      aMember(2, "Omri", "member"),
      aMember(3, "Amit", "member"),
    ]);
  vi.mocked(listDatasets).mockReset().mockResolvedValue([covid, pandora]);
  vi.mocked(listRuns)
    .mockReset()
    .mockResolvedValue([
      aRun(14, 2, "failed", { type: "questionnaire" }),
      aRun(13, 1, "running", { finished_at: null }),
      aRun(12, 2, "succeeded"),
      aRun(11, 1, "cancelled"),
    ]);
});

test("the header shows the owners, the number of members and the creation date, and no upload button", async () => {
  vi.mocked(listMembers).mockResolvedValue([
    aMember(1, "Noa Tal", "owner"),
    aMember(2, "Dana Levi", "owner"),
    aMember(3, "Omri", "member"),
  ]);
  renderPage();

  expect(screen.getByRole("heading", { level: 1, name: "Depression study" })).toBeTruthy();
  expect(
    await screen.findByText(
      "Owners: Noa Tal, Dana Levi · 3 members · Created 12 Oct 2026 · Your role: Member",
    ),
  ).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Upload dataset" })).toBeNull();
});

test("the header keeps the date and role when the members don't load", async () => {
  vi.mocked(listMembers).mockRejectedValue(new Error("down"));
  renderPage();

  await screen.findByText("covid_healthcare_workers");
  expect(screen.getByText("Created 12 Oct 2026 · Your role: Member")).toBeTruthy();
});

test("a project with no owner leaves the owners out, and an admin who isn't a member has no role", async () => {
  vi.mocked(listMembers).mockResolvedValue([aMember(2, "Omri", "member")]);
  renderPage({ ...project, my_role: null });

  expect(
    await screen.findByText("1 member · Created 12 Oct 2026 · Your role: No role"),
  ).toBeTruthy();
});

test("the cards add up the datasets and count the finished runs, with nothing made up", async () => {
  renderPage();

  expect(await screen.findByText("14,413")).toBeTruthy();
  expect(screen.getByText("3,916,982")).toBeTruthy();
  expect(screen.getAllByText("in 2 datasets")).toHaveLength(2);
  const finishedRuns = screen.getByText("Finished runs").parentElement as HTMLElement;
  expect(within(finishedRuns).getByText("1")).toBeTruthy();
  expect(screen.getByText("of 4 runs")).toBeTruthy();
});

test("each coverage cell shows its state and opens the right page", async () => {
  renderPage();

  const [, covidEmotions, covidQuestionnaire] = await cellsOf("covid_healthcare_workers");
  expect(
    within(covidEmotions).getByRole("link", { name: "Done · 14 Dec 2026" }).getAttribute("href"),
  ).toBe("/projects/1/emotions?dataset=2");
  expect(
    within(covidQuestionnaire).getByRole("link", { name: "Failed" }).getAttribute("href"),
  ).toBe("/projects/1/runs/14");

  const [, pandoraEmotions, pandoraQuestionnaire] = await cellsOf("pandora_v1");
  expect(
    within(pandoraEmotions).getByRole("link", { name: "Running · 40%" }).getAttribute("href"),
  ).toBe("/projects/1/runs/13");
  expect(
    within(pandoraQuestionnaire).getByRole("link", { name: "Not run" }).getAttribute("href"),
  ).toBe("/projects/1/questionnaires?dataset=1");
});

test("a running run with no total yet says Running, not 0%", async () => {
  vi.mocked(listRuns).mockResolvedValue([
    aRun(13, 1, "running", { finished_at: null, progress: { done: 12, total: null } }),
  ]);
  renderPage();

  const [, pandoraEmotions] = await cellsOf("pandora_v1");
  expect(within(pandoraEmotions).getByRole("link", { name: "Running" })).toBeTruthy();
});

test("clicking Dataset doesn't sort, since the table shows only the newest 5", async () => {
  vi.mocked(listDatasets).mockResolvedValue([
    aDataset(2, "zeta_newest", 1, 1),
    aDataset(1, "alpha_older", 1, 1),
  ]);
  renderPage();

  await screen.findByText("zeta_newest");
  await userEvent.click(screen.getByRole("columnheader", { name: "Dataset" }));

  const names = screen
    .getAllByRole("row")
    .slice(1)
    .map((row) => row.textContent);
  expect(names[0]).toMatch(/^zeta_newest/);
});

test("each analysis in the shared list is a column", async () => {
  renderPage();

  await screen.findByText("covid_healthcare_workers");
  const headers = screen.getAllByRole("columnheader").map((header) => header.textContent);
  expect(headers).toEqual(["Dataset", "Emotions", "Questionnaires"]);
});

test("the table shows the 5 newest datasets and links to the rest", async () => {
  vi.mocked(listDatasets).mockResolvedValue(
    [6, 5, 4, 3, 2, 1].map((id) => aDataset(id, `dataset_${id}`, 1, 1)),
  );
  renderPage();

  expect(await screen.findByText("dataset_6")).toBeTruthy();
  expect(screen.getByText("dataset_2")).toBeTruthy();
  expect(screen.queryByText("dataset_1")).toBeNull();
  expect(screen.getByRole("link", { name: "View all datasets" }).getAttribute("href")).toBe(
    "/projects/1/datasets",
  );
});

test("the table refreshes while a run is active and stops when none is", async () => {
  vi.mocked(listRuns)
    .mockResolvedValueOnce([aRun(13, 1, "running", { finished_at: null })])
    .mockResolvedValue([aRun(13, 1, "succeeded")]);
  renderPage();

  expect(await screen.findByRole("link", { name: "Done · 14 Dec 2026" })).toBeTruthy();
  const calls = vi.mocked(listRuns).mock.calls.length;
  await new Promise((resolve) => setTimeout(resolve, 100));
  expect(vi.mocked(listRuns).mock.calls.length).toBe(calls);
});

test("a project with no datasets shows one empty state that offers the upload", async () => {
  vi.mocked(listDatasets).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("Upload your first dataset")).toBeTruthy();
  expect(screen.queryByText("Authors")).toBeNull();
  expect(screen.queryByText("Analysis coverage")).toBeNull();
  expect(screen.getByRole("link", { name: "Upload dataset" }).getAttribute("href")).toBe(
    "/projects/1/datasets/upload",
  );
});

test("runs that don't load leave the dataset cards in place", async () => {
  vi.mocked(listRuns).mockRejectedValue(new Error("down"));
  renderPage();

  expect(await screen.findByText(/The runs didn't load/)).toBeTruthy();
  expect(screen.getByText("14,413")).toBeTruthy();
  expect(screen.queryByText("Finished runs")).toBeNull();
});

test("datasets that don't load show their error under the header", async () => {
  vi.mocked(listDatasets).mockRejectedValue(new Error("down"));
  renderPage();

  expect(await screen.findByText(/The datasets didn't load/)).toBeTruthy();
  expect(screen.getByRole("heading", { level: 1, name: "Depression study" })).toBeTruthy();
});

test("while loading, no number shows", () => {
  vi.mocked(listDatasets).mockReturnValue(new Promise(() => {}));
  renderPage();

  expect(screen.queryByText("Authors")).toBeNull();
  return waitFor(() => expect(listDatasets).toHaveBeenCalledWith(1));
});
