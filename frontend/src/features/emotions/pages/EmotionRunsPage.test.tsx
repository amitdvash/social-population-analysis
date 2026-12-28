import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { beforeEach, expect, onTestFinished, test, vi } from "vitest";

import { ApiError } from "../../../api/client";
import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { mockScreenWidth } from "../../../shared/mockScreenWidth";
import { cancelRun, listResumeOptions, resumeRun, stopRun, type Run } from "../../../shared/runs";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import * as api from "../api";
import { EmotionRunsPage } from "./EmotionRunsPage";

vi.mock("../../../shared/datasets", () => ({ listDatasets: vi.fn() }));
vi.mock("../../../shared/runs", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../shared/runs")>()),
  // So the test of the automatic refresh doesn't wait 5 s.
  REFRESH_MS: 20,
  listResumeOptions: vi.fn(),
  resumeRun: vi.fn(),
  cancelRun: vi.fn(),
  stopRun: vi.fn(),
}));
vi.mock("../api", async (importOriginal) => ({
  ...(await importOriginal<typeof api>()),
  listEmotionRuns: vi.fn(),
  startEmotionRun: vi.fn(),
}));

const covid: DatasetOut = {
  id: 2,
  project_id: 1,
  name: "covid_healthcare_workers",
  uploaded_by: { user_id: 1, full_name: "Omri" },
  created_at: "2026-12-05T10:00:00Z",
  report: {
    authors_read: 4200,
    authors_kept: 4125,
    posts_read: 812430,
    posts_kept: 812430,
    rejected_authors: {},
    rejected_posts: {},
    population_counts: { Doctors: 2310, Nurses: 1810 },
    authors_without_population: 5,
  },
};
const unnamed: DatasetOut = {
  ...covid,
  id: 3,
  name: "pandora_v1",
  report: {
    ...covid.report,
    authors_kept: 905,
    population_counts: null,
    authors_without_population: null,
  },
};

const aRun = (id: number, overrides: Partial<Run> = {}): Run => ({
  id,
  project_id: 1,
  type: "emotions",
  title: "Emotions · covid_healthcare_workers",
  params: { dataset_id: 2 },
  status: "succeeded",
  progress: { done: 10, total: 10 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-01T09:00:00Z",
  queued_at: "2026-12-01T09:00:00Z",
  started_at: "2026-12-01T09:01:00Z",
  finished_at: "2026-12-01T12:00:00Z",
  ...overrides,
});
const succeeded = aRun(13);
const running = aRun(14, {
  status: "running",
  progress: { done: 12, total: 40 },
  finished_at: null,
});
const failed = aRun(12, { status: "failed", progress: { done: 3, total: 40 } });

function OpenedPage({ name }: { name: string }) {
  return (
    <h1>
      {name} {useParams().runId}
    </h1>
  );
}

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/emotions"]}>
          <Routes>
            <Route path="projects/:projectId/emotions" element={<EmotionRunsPage />} />
            <Route
              path="projects/:projectId/emotions/:runId"
              element={<OpenedPage name="Scores of run" />}
            />
            <Route
              path="projects/:projectId/runs/:runId"
              element={<OpenedPage name="Progress of run" />}
            />
            <Route path="projects/:projectId/datasets/upload" element={<h1>Upload a dataset</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const rowOf = async (id: number) =>
  (await screen.findByRole("gridcell", { name: `#${id}` })).closest("[role=row]") as HTMLElement;

const COVID_COUNT = "POST /api/projects/1/datasets/2/selection-count";
const everyCovidPost = {
  authors: 4125,
  posts: 812430,
  populations: [
    { population: "Doctors", authors: 2310, posts: 500000 },
    { population: "Nurses", authors: 1810, posts: 312000 },
    { population: null, authors: 5, posts: 430 },
  ],
};

/** The features, and each dataset's days, languages and count, for the run dialog. */
function answerApi(routes: FakeRoutes = {}): Request[] {
  const days = { first_post_day: "2020-03-01", last_post_day: "2021-12-31" };
  return fakeApi({
    "GET /api/features": { status: 200, body: [{ key: "emotions", ready: true, reason: null }] },
    "GET /api/projects/1/datasets/2/post-scope": {
      status: 200,
      body: { ...days, languages: [{ language: "en", posts: 600000 }] },
    },
    "GET /api/projects/1/datasets/3/post-scope": {
      status: 200,
      body: { ...days, languages: null },
    },
    [COVID_COUNT]: { status: 200, body: everyCovidPost },
    "POST /api/projects/1/datasets/3/selection-count": {
      status: 200,
      body: {
        authors: 905,
        posts: 41000,
        populations: [{ population: null, authors: 905, posts: 41000 }],
      },
    },
    ...routes,
  });
}

beforeEach(() => {
  vi.mocked(listDatasets).mockReset().mockResolvedValue([covid, unnamed]);
  vi.mocked(api.listEmotionRuns).mockReset().mockResolvedValue([running, succeeded, failed]);
  vi.mocked(api.startEmotionRun).mockReset();
  vi.mocked(resumeRun).mockReset();
  vi.mocked(listResumeOptions).mockReset().mockResolvedValue([]);
  vi.mocked(cancelRun).mockReset();
  vi.mocked(stopRun).mockReset();
  answerApi();
});

/**
 * Renders the page, opens the run dialog and chooses a dataset whose name starts with `name`.
 * No run is active, so the list doesn't reload under the dialog every REFRESH_MS.
 */
async function openRunDialog(name: string) {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([succeeded, failed]);
  renderPage();
  await rowOf(13);
  await userEvent.click(screen.getByRole("button", { name: "Run emotion analysis" }));
  const dialog = screen.getByRole("dialog", { name: "Run emotion analysis" });
  await userEvent.click(within(dialog).getByRole("combobox", { name: "Dataset" }));
  await userEvent.click(screen.getByRole("option", { name: new RegExp(`^${name}`) }));
  return dialog;
}

const startButton = (dialog: HTMLElement) =>
  within(dialog).getByRole("button", { name: "Start run" }) as HTMLButtonElement;

/**
 * Waits until the dialog has counted its choice, which lets the run start: the dataset's days,
 * then the count's delay, more than waitFor's 1 s on a busy test machine.
 */
const counted = (dialog: HTMLElement) =>
  waitFor(() => expect(startButton(dialog).disabled).toBe(false), { timeout: 3000 });

test("while the models are not set up, the runs show and a new run can't start", async () => {
  fakeApi({
    "GET /api/features": {
      status: 200,
      body: [
        { key: "emotions", ready: false, reason: "The emotion models are not downloaded yet." },
      ],
    },
  });
  renderPage();

  expect(
    await screen.findByText("New runs can't start yet. The emotion models are not downloaded yet."),
  ).toBeTruthy();
  expect(await rowOf(14)).toBeTruthy();
  expect(
    screen.getByRole("button", { name: "Run emotion analysis" }).hasAttribute("disabled"),
  ).toBe(true);
});

test("lists each run with its dataset, authors, status, progress and start", async () => {
  renderPage();

  expect(await screen.findByRole("heading", { name: "Emotions" })).toBeTruthy();
  expect(screen.getByText(/never a diagnosis/)).toBeTruthy();
  const row = await rowOf(14);
  expect(within(row).getByText("covid_healthcare_workers")).toBeTruthy();
  expect(within(row).getByText("4,125")).toBeTruthy();
  expect(within(row).getByText("Running")).toBeTruthy();
  expect(within(row).getByText("12 / 40 batches")).toBeTruthy();
  expect(within(row).getByRole("progressbar").getAttribute("aria-valuenow")).toBe("30");
  expect(within(row).getByText("1 Dec 2026")).toBeTruthy();
  expect(within(await rowOf(13)).getByText("Done")).toBeTruthy();
});

test("a run of chosen populations counts only their authors, a sample at most its group", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    aRun(20, {
      params: {
        dataset_id: 2,
        populations: [
          { population: "Doctors", authors: 20 },
          { population: "Nurses", authors: null },
          { population: null, authors: 50 },
        ],
        sample_seed: 7,
      },
    }),
    aRun(21, { params: { dataset_id: 3, populations: [{ population: null, authors: 40 }] } }),
    aRun(22, { params: { dataset_id: 3 } }),
  ]);
  renderPage();

  // 20 Doctors, every Nurse, and the 5 authors without a population.
  expect(within(await rowOf(20)).getByText("1,835")).toBeTruthy();
  expect(within(await rowOf(21)).getByText("40")).toBeTruthy();
  expect(within(await rowOf(22)).getByText("905")).toBeTruthy();
});

test("a run that recorded what it reads shows its authors and posts", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    {
      ...aRun(23, {
        params: { dataset_id: 2, post_filters: [{ kind: "languages", languages: ["en"] }] },
      }),
      selection: {
        authors: 1200,
        posts: 48210,
        populations: [{ population: "Doctors", authors: 1200, posts: 48210 }],
      },
    },
  ]);
  renderPage();

  const row = await rowOf(23);
  expect(within(row).getByText("1,200")).toBeTruthy();
  expect(within(row).getByText("48,210")).toBeTruthy();
});

test("each run shows its scope next to its recorded authors and posts", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    aRun(30),
    {
      ...aRun(31, {
        params: {
          dataset_id: 2,
          populations: [
            { population: "Doctors", authors: 20 },
            { population: "Nurses", authors: null },
          ],
          sample_seed: 7,
          post_filters: [
            { kind: "date_range", first_day: "2021-01-01", last_day: "2021-12-31" },
            { kind: "languages", languages: ["en", "he"] },
          ],
        },
      }),
      selection: {
        authors: 1830,
        posts: 98000,
        populations: [
          { population: "Doctors", authors: 20, posts: 900 },
          { population: "Nurses", authors: 1810, posts: 97100 },
        ],
      },
    },
    aRun(32, { params: { dataset_id: 3, populations: [{ population: null, authors: 40 }] } }),
  ]);
  renderPage();

  expect(within(await rowOf(30)).getByText("All authors, all posts")).toBeTruthy();
  const scoped = await rowOf(31);
  expect(
    within(scoped).getByText(
      "Doctors: a random sample of 20 · Nurses: all · Posts from 1 Jan 2021 to 31 Dec 2021 · Languages: en, he",
    ),
  ).toBeTruthy();
  expect(within(scoped).getByText("1,830")).toBeTruthy();
  expect(within(scoped).getByText("98,000")).toBeTruthy();
  expect(
    within(await rowOf(32)).getByText("A random sample of 40 authors, all posts"),
  ).toBeTruthy();
});

test("a filtered run that has not recorded its counts shows no author count", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    aRun(24, {
      status: "queued",
      progress: { done: 0, total: null },
      params: { dataset_id: 2, post_filters: [{ kind: "languages", languages: ["en"] }] },
      started_at: null,
      finished_at: null,
    }),
  ]);
  renderPage();

  const row = await rowOf(24);
  expect(within(row).queryByText("4,125")).toBeNull();
  expect(within(row).getAllByText("—")).toHaveLength(2);
});

test("a run whose dataset was deleted shows its id, and no author count", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([aRun(15, { params: { dataset_id: 7 } })]);
  renderPage();

  const row = await rowOf(15);
  expect(within(row).getByText("Dataset #7")).toBeTruthy();
  expect(within(row).getByText("—")).toBeTruthy();
});

test("a queued run has not started", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    aRun(16, {
      status: "queued",
      progress: { done: 0, total: null },
      queued_at: new Date().toISOString(),
      started_at: null,
      finished_at: null,
    }),
  ]);
  renderPage();

  const row = await rowOf(16);
  expect(within(row).getByText("Queued")).toBeTruthy();
  expect(within(row).getByText("0 batches")).toBeTruthy();
  expect(within(row).getByText("—")).toBeTruthy();
});

test.each([
  ["no button", [succeeded], "50px"],
  ["Stop and Cancel", [running, succeeded, failed], "147px"],
])("the actions column fits %s", async (_buttons, runs, width) => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue(runs);
  renderPage();

  await rowOf(13);
  const header = document.querySelector<HTMLElement>(
    '.MuiDataGrid-columnHeader[data-field="actions"]',
  );
  expect(header?.style.width).toBe(width);
});

test("on a phone the dataset column keeps the table's readable width", async () => {
  // DataGrid measures its box, which jsdom doesn't lay out: a table as wide as the phone.
  const spies = [
    ...(["clientWidth", "offsetWidth"] as const).map((size) =>
      vi.spyOn(HTMLElement.prototype, size, "get").mockReturnValue(358),
    ),
    vi
      .spyOn(HTMLElement.prototype, "getBoundingClientRect")
      .mockReturnValue(new DOMRect(0, 0, 358, 600)),
  ];
  onTestFinished(() => spies.forEach((spy) => spy.mockRestore()));
  mockScreenWidth(390);
  renderPage();

  await rowOf(13);
  expect(screen.getByRole("columnheader", { name: "Dataset and scope" }).style.width).toBe("160px");
});

test("a finished run opens its scores", async () => {
  renderPage();

  await userEvent.click(await rowOf(13));

  expect(await screen.findByRole("heading", { name: "Scores of run 13" })).toBeTruthy();
});

test.each([
  ["running", running],
  ["failed", failed],
  ["stopped", aRun(11, { status: "stopped" })],
  ["cancelled", aRun(10, { status: "cancelled" })],
])("a %s run opens its progress", async (_status, run) => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([run]);
  renderPage();

  await userEvent.click(await rowOf(run.id));

  expect(await screen.findByRole("heading", { name: `Progress of run ${run.id}` })).toBeTruthy();
});

test("Resume, Stop and Cancel show only where they apply", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    running,
    succeeded,
    failed,
    aRun(11, { status: "stopped", progress: { done: 7, total: 40 } }),
    aRun(10, { status: "cancelled" }),
  ]);
  renderPage();

  const runningRow = await rowOf(14);
  expect(within(runningRow).getByRole("button", { name: "Stop" })).toBeTruthy();
  expect(within(runningRow).getByRole("button", { name: "Cancel" })).toBeTruthy();
  expect(within(runningRow).queryByRole("button", { name: "Resume" })).toBeNull();
  const stoppedRow = await rowOf(11);
  expect(within(stoppedRow).getByText("Stopped")).toBeTruthy();
  expect(within(stoppedRow).getByText("7 / 40 batches")).toBeTruthy();
  expect(within(stoppedRow).getByRole("button", { name: "Resume" })).toBeTruthy();
  expect(within(stoppedRow).queryByRole("button", { name: "Stop" })).toBeNull();
  expect(within(stoppedRow).queryByRole("button", { name: "Cancel" })).toBeNull();
  expect(within(await rowOf(10)).queryByRole("button")).toBeNull();
  const failedRow = await rowOf(12);
  expect(within(failedRow).getByRole("button", { name: "Resume" })).toBeTruthy();
  expect(within(failedRow).queryByRole("button", { name: "Cancel" })).toBeNull();
  expect(within(failedRow).queryByRole("button", { name: "Stop" })).toBeNull();
  expect(within(await rowOf(13)).queryByRole("button")).toBeNull();
});

test("Resume resumes the run and stays on the list", async () => {
  vi.mocked(resumeRun).mockResolvedValue({ ...failed, status: "queued" });
  renderPage();

  await userEvent.click(within(await rowOf(12)).getByRole("button", { name: "Resume" }));

  expect(resumeRun).toHaveBeenCalledWith(1, 12);
  expect(screen.getByRole("heading", { name: "Emotions" })).toBeTruthy();
});

test("Stop stops the run, to resume later, and stays on the list", async () => {
  vi.mocked(stopRun).mockResolvedValue({ ...running, status: "stopped" });
  renderPage();

  await userEvent.click(within(await rowOf(14)).getByRole("button", { name: "Stop" }));

  expect(stopRun).toHaveBeenCalledWith(1, 14);
  expect(cancelRun).not.toHaveBeenCalled();
  expect(screen.queryByRole("heading", { name: /Progress of run/ })).toBeNull();
});

test("a refused stop says why", async () => {
  vi.mocked(stopRun).mockRejectedValue(
    new ApiError(409, { code: "job_not_stoppable", message: "This run already finished." }),
  );
  renderPage();

  await userEvent.click(within(await rowOf(14)).getByRole("button", { name: "Stop" }));

  expect(await screen.findByText("This run already finished.")).toBeTruthy();
});

test("a refused resume says why", async () => {
  vi.mocked(resumeRun).mockRejectedValue(
    new ApiError(409, { code: "active_job_limit_reached", message: "You have 2 active runs." }),
  );
  renderPage();

  await userEvent.click(within(await rowOf(12)).getByRole("button", { name: "Resume" }));

  expect(await screen.findByText("You have 2 active runs.")).toBeTruthy();
});

test("Cancel asks first, then cancels the run", async () => {
  vi.mocked(cancelRun).mockResolvedValue({ ...running, status: "cancelled" });
  renderPage();

  await userEvent.click(within(await rowOf(14)).getByRole("button", { name: "Cancel" }));
  const dialog = screen.getByRole("dialog", {
    name: "Cancel Emotions · covid_healthcare_workers · run #14?",
  });
  expect(cancelRun).not.toHaveBeenCalled();
  await userEvent.click(within(dialog).getByRole("button", { name: "Cancel run" }));

  expect(cancelRun).toHaveBeenCalledWith(1, 14);
  expect(screen.queryByRole("heading", { name: /Progress of run/ })).toBeNull();
});

test("while a run is active the list reloads, and shows it finished", async () => {
  vi.mocked(api.listEmotionRuns)
    .mockResolvedValueOnce([running])
    .mockResolvedValue([{ ...running, status: "succeeded", progress: { done: 40, total: 40 } }]);
  renderPage();
  expect(within(await rowOf(14)).getByText("Running")).toBeTruthy();

  expect(await screen.findByText("Done")).toBeTruthy();
});

test("with no runs it offers to run the analysis", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("No emotion runs yet")).toBeTruthy();
  const status = screen.getByRole("status");
  await userEvent.click(within(status).getByRole("button", { name: "Run emotion analysis" }));
  expect(screen.getByRole("dialog", { name: "Run emotion analysis" })).toBeTruthy();
});

test("with no datasets it points to uploading one, and cannot start a run", async () => {
  vi.mocked(listDatasets).mockResolvedValue([]);
  vi.mocked(api.listEmotionRuns).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("No datasets yet")).toBeTruthy();
  expect(screen.queryByText("No emotion runs yet")).toBeNull();
  const runButton = screen.getByRole("button", { name: "Run emotion analysis" });
  expect(runButton.hasAttribute("disabled")).toBe(true);
  await userEvent.click(screen.getByRole("link", { name: "Upload dataset" }));
  expect(await screen.findByRole("heading", { name: "Upload a dataset" })).toBeTruthy();
});

test("a failed load says what failed and offers to retry", async () => {
  vi.mocked(api.listEmotionRuns).mockRejectedValue(new Error("down"));
  renderPage();

  expect(await screen.findByText(/The emotion runs didn't load/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("when the datasets don't load, the runs still show and the datasets can be retried", async () => {
  vi.mocked(listDatasets).mockRejectedValueOnce(new Error("down"));
  renderPage();

  const row = await rowOf(13);
  expect(within(row).getByText("Dataset #2")).toBeTruthy();
  expect(await screen.findByText(/The datasets didn't load/)).toBeTruthy();
  expect(screen.queryByText(/The emotion runs didn't load/)).toBeNull();

  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await within(row).findByText("covid_healthcare_workers")).toBeTruthy();
  expect(screen.queryByText(/The datasets didn't load/)).toBeNull();
});

test("Run emotion analysis starts a run on the chosen dataset and opens it", async () => {
  vi.mocked(api.startEmotionRun).mockResolvedValue(aRun(15, { status: "queued" }));
  vi.mocked(api.listEmotionRuns).mockResolvedValue([succeeded, failed]);
  renderPage();
  await rowOf(13);

  await userEvent.click(screen.getByRole("button", { name: "Run emotion analysis" }));
  const dialog = screen.getByRole("dialog", { name: "Run emotion analysis" });
  expect(within(dialog).getByText(/Posts do not leave the server/)).toBeTruthy();
  expect(within(dialog).queryByRole("combobox", { name: "Model" })).toBeNull();
  expect(startButton(dialog).disabled).toBe(true);
  await userEvent.click(within(dialog).getByRole("combobox", { name: "Dataset" }));
  await userEvent.click(
    screen.getByRole("option", { name: "covid_healthcare_workers · 812,430 posts" }),
  );
  await counted(dialog);
  await userEvent.click(startButton(dialog));

  // Every author and every post: the params are the dataset's alone, as before.
  expect(api.startEmotionRun).toHaveBeenCalledWith(1, { dataset_id: 2 });
  expect(await screen.findByRole("heading", { name: "Progress of run 15" })).toBeTruthy();
});

test("a run of one population's sample sends it, with the sample's size by the counts", async () => {
  vi.mocked(api.startEmotionRun).mockResolvedValue(aRun(15, { status: "queued" }));
  const doctors = {
    authors: 2310,
    posts: 500000,
    populations: [{ population: "Doctors", authors: 2310, posts: 500000 }],
  };
  const requests = answerApi({ [COVID_COUNT]: { status: 200, body: doctors } });
  const dialog = await openRunDialog("covid_healthcare_workers");

  await userEvent.click(await within(dialog).findByRole("combobox", { name: "Authors to score" }));
  await userEvent.click(screen.getByRole("option", { name: "Choose per population" }));
  await userEvent.click(within(dialog).getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  await userEvent.click(
    within(dialog).getByRole("checkbox", { name: "No population · 5 authors" }),
  );
  await userEvent.type(
    within(dialog).getByRole("spinbutton", { name: "How many of Doctors" }),
    "20",
  );
  await counted(dialog);

  const matching = within(dialog).getByText("Doctors", { selector: "dt" }).nextElementSibling;
  expect(matching?.textContent).toBe("2,310 authors · 500,000 posts · a sample of 20 authors");
  const counts = requests.filter((request) => request.url.endsWith("/selection-count"));
  expect(await counts.at(-1)?.clone().json()).toEqual({ populations: ["Doctors"] });
  await userEvent.click(startButton(dialog));

  // No seed was set, so the server draws a new one.
  expect(api.startEmotionRun).toHaveBeenCalledWith(1, {
    dataset_id: 2,
    populations: [{ population: "Doctors", authors: 20 }],
  });
});

test("a run of some dates and a language sends them, counted as the endpoint says", async () => {
  vi.mocked(api.startEmotionRun).mockResolvedValue(aRun(15, { status: "queued" }));
  const inEnglish = { ...everyCovidPost, authors: 3000, posts: 410000 };
  const requests = answerApi({ [COVID_COUNT]: { status: 200, body: inEnglish } });
  const dialog = await openRunDialog("covid_healthcare_workers");

  fireEvent.change(
    (await within(dialog).findByRole("group", { name: "To" })).querySelector("input")!,
    { target: { value: "30 Jun 2021" } },
  );
  await userEvent.click(within(dialog).getByRole("combobox", { name: "Languages" }));
  await userEvent.click(screen.getByRole("option", { name: "en · 600,000 posts" }));
  await userEvent.keyboard("{Escape}");
  await counted(dialog);

  const matching = within(dialog).getByText("Matching", { selector: "dt" }).nextElementSibling;
  expect(matching?.textContent).toBe("3,000 authors · 410,000 posts");
  const postFilters = [
    { kind: "date_range", last_day: "2021-06-30" },
    { kind: "languages", languages: ["en"] },
  ];
  const counts = requests.filter((request) => request.url.endsWith("/selection-count"));
  expect(await counts.at(-1)?.clone().json()).toEqual({ post_filters: postFilters });
  await userEvent.click(startButton(dialog));

  expect(api.startEmotionRun).toHaveBeenCalledWith(1, {
    dataset_id: 2,
    post_filters: postFilters,
  });
});

test("a choice no post matches can't start, and the dialog says why", async () => {
  answerApi({ [COVID_COUNT]: { status: 200, body: { authors: 0, posts: 0, populations: [] } } });
  const dialog = await openRunDialog("covid_healthcare_workers");

  expect(
    await within(dialog).findByText(
      "No posts match this choice. Choose other populations, dates or languages.",
      {},
      { timeout: 3000 },
    ),
  ).toBeTruthy();
  expect(startButton(dialog).disabled).toBe(true);
});

test("a run with no population chosen can't start, and the dialog says why", async () => {
  const dialog = await openRunDialog("covid_healthcare_workers");
  await counted(dialog);

  await userEvent.click(within(dialog).getByRole("combobox", { name: "Authors to score" }));
  await userEvent.click(screen.getByRole("option", { name: "Choose per population" }));
  for (const name of [
    "Doctors · 2,310 authors",
    "Nurses · 1,810 authors",
    "No population · 5 authors",
  ]) {
    await userEvent.click(within(dialog).getByRole("checkbox", { name }));
  }

  expect(within(dialog).getByText("Choose at least one population to analyze.")).toBeTruthy();
  expect(startButton(dialog).disabled).toBe(true);
});

test.each([
  ["selection_without_posts", /No posts match this choice/],
  ["population_without_authors", /A chosen population has no author with a post/],
  ["filter_column_not_mapped", /This dataset has no language column/],
])("a run refused as %s says how to fix it", async (code, message) => {
  vi.mocked(api.startEmotionRun).mockRejectedValue(new ApiError(422, { code, message: "No." }));
  const dialog = await openRunDialog("pandora_v1");
  await counted(dialog);

  await userEvent.click(startButton(dialog));

  expect(await within(dialog).findByText(message)).toBeTruthy();
});

test("a run refused because too many are active says so in the dialog", async () => {
  vi.mocked(api.startEmotionRun).mockRejectedValue(
    new ApiError(409, { code: "active_job_limit_reached", message: "Too many." }),
  );
  const dialog = await openRunDialog("pandora_v1");
  await counted(dialog);
  await userEvent.click(startButton(dialog));

  expect(await within(dialog).findByText(/Too many runs are active/)).toBeTruthy();
});

test("a run identical to an active one links to that run instead", async () => {
  vi.mocked(api.startEmotionRun).mockRejectedValue(
    new ApiError(409, {
      code: "same_run_active",
      message: "An identical emotion run is already queued or running: run #14.",
      details: { run_id: 14 },
    }),
  );
  const dialog = await openRunDialog("covid_healthcare_workers");
  await counted(dialog);
  await userEvent.click(startButton(dialog));

  expect(await within(dialog).findByText(/already queued or running on this dataset/)).toBeTruthy();
  await userEvent.click(within(dialog).getByRole("link", { name: "Open run #14" }));
  expect(await screen.findByRole("heading", { name: "Progress of run 14" })).toBeTruthy();
});

const findRun = () => screen.findByRole("textbox", { name: "Find a run" });
const listedRuns = () =>
  screen.getAllByRole("gridcell").filter((cell) => /^#\d+$/.test(cell.textContent ?? ""));

test.each(["13", "#13", " #13 "])("finding %j leaves only run #13", async (text) => {
  renderPage();
  await rowOf(14);

  await userEvent.type(await findRun(), text);

  expect(listedRuns().map((cell) => cell.textContent)).toEqual(["#13"]);
});

test("a dataset's name finds its runs, in any case", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    running,
    aRun(15, { params: { dataset_id: 3 } }),
    succeeded,
  ]);
  renderPage();
  await rowOf(14);

  await userEvent.type(await findRun(), "PANDORA");

  expect(listedRuns().map((cell) => cell.textContent)).toEqual(["#15"]);
});

test("Enter opens the one run found; an unfinished one opens its progress", async () => {
  renderPage();
  await rowOf(14);

  await userEvent.type(await findRun(), "14{Enter}");

  expect(await screen.findByRole("heading", { name: "Progress of run 14" })).toBeTruthy();
});

test("Enter opens a finished run's scores", async () => {
  renderPage();
  await rowOf(13);

  await userEvent.type(await findRun(), "#13{Enter}");

  expect(await screen.findByRole("heading", { name: "Scores of run 13" })).toBeTruthy();
});

test("Enter with several runs found opens none", async () => {
  renderPage();
  await rowOf(14);

  await userEvent.type(await findRun(), "covid{Enter}");

  expect(listedRuns()).toHaveLength(3);
  expect(screen.queryByRole("heading", { name: /of run/ })).toBeNull();
});

test("a search that finds nothing says so, and Clear search lists every run again", async () => {
  renderPage();
  await rowOf(14);

  await userEvent.type(await findRun(), "99");

  expect(screen.getByText('No run matches "99"')).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Clear search" }));
  expect(listedRuns()).toHaveLength(3);
  expect(((await findRun()) as HTMLInputElement).value).toBe("");
});
