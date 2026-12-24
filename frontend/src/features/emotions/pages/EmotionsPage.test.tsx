import { ThemeProvider } from "@mui/material/styles";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { ApiError } from "../../../api/client";
import { theme } from "../../../design-system/theme";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { mockElementWidths } from "../../../shared/mockElementWidths";
import type { Run } from "../../../shared/runs";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import * as api from "../api";
import { EmotionsPage } from "./EmotionsPage";

vi.mock("../../../shared/datasets", () => ({ listDatasets: vi.fn() }));
// So the test of the automatic refresh doesn't wait 5 s.
vi.mock("../../../shared/runs", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../shared/runs")>()),
  REFRESH_MS: 20,
}));
vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    listEmotionRuns: vi.fn(),
    getPopulationScores: vi.fn(),
    getAuthorScores: vi.fn(),
    getPopulationScoresOverTime: vi.fn(),
    startEmotionRun: vi.fn(),
  };
});

const aDataset = (id: number, name: string, postsKept: number): DatasetOut => ({
  id,
  project_id: 1,
  name,
  uploaded_by: { user_id: 1, full_name: "Omri" },
  created_at: "2026-12-05T10:00:00Z",
  report: {
    authors_read: 10,
    authors_kept: 10,
    posts_read: postsKept,
    posts_kept: postsKept,
    rejected_authors: {},
    rejected_posts: {},
    population_counts: { Doctors: 2310, Nurses: 1810 },
    authors_without_population: 5,
  },
});
const covid = aDataset(2, "covid_healthcare_workers", 812430);
const pandora = aDataset(1, "pandora_v1", 3104552);

const aRun = (id: number, datasetId: number, overrides: Partial<Run> = {}): Run => ({
  id,
  project_id: 1,
  type: "emotions",
  params: { dataset_id: datasetId },
  status: "succeeded",
  progress: { done: 10, total: 10 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-14T09:00:00Z",
  queued_at: "2026-12-14T09:00:00Z",
  started_at: "2026-12-14T09:01:00Z",
  finished_at: "2026-12-14T12:00:00Z",
  ...overrides,
});
const newestRun = aRun(13, 2);
const olderRun = aRun(9, 2, { finished_at: "2026-12-01T12:00:00Z" });

// The 38 scores of the API, all 0 unless a test says otherwise.
const EMOTIONS = [
  ...["admiration", "amusement", "anger", "annoyance", "approval", "caring", "confusion"],
  ...["curiosity", "desire", "disappointment", "disapproval", "disgust", "embarrassment"],
  ...["excitement", "fear", "gratitude", "grief", "joy", "love", "nervousness", "optimism"],
  ...["pride", "realization", "relief", "remorse", "sadness", "surprise"],
];
const SCORE_KEYS = [
  ...EMOTIONS.map((label) => `emotion_${label}`),
  ...["anger", "disgust", "fear", "joy", "sadness", "surprise"].map((group) => `ekman_${group}`),
  "emotion_neutral",
  "sentiment_negative",
  "sentiment_neutral",
  "sentiment_positive",
  "polarity",
];
const scoresOf = (scores: Record<string, number>) => ({
  ...Object.fromEntries(SCORE_KEYS.map((key) => [key, 0])),
  ...scores,
});

const populationScores: api.PopulationScoresList = {
  aggregation_version: "1",
  provenance: {
    models: {
      "Horizon-Labs/multilingual-sentiment-base": "527798bd",
      "Horizon-Labs/multilingual-emotions-base": "e45e74a5",
    },
  },
  note: "Provisional.",
  items: [
    {
      population: "Doctors",
      author_count: 2310,
      scores: scoresOf({
        emotion_fear: 0.2,
        emotion_sadness: 0.3,
        emotion_joy: 0.1,
        sentiment_negative: 0.5,
      }),
    },
    {
      population: "Nurses",
      author_count: 1810,
      scores: scoresOf({
        emotion_fear: 0.4,
        emotion_sadness: 0.25,
        emotion_joy: 0.15,
        sentiment_negative: 0.6,
      }),
    },
    {
      population: null,
      author_count: 5,
      scores: scoresOf({
        emotion_fear: 0.1,
        emotion_sadness: 0.1,
        emotion_joy: 0.2,
        sentiment_negative: 0.3,
      }),
    },
  ],
};

const authorsPage = (total: number, page = 1): api.AuthorScoresPage => ({
  aggregation_version: "1",
  provenance: {},
  note: "Provisional.",
  items: [
    {
      author_id: `u_${page}01`,
      population: "Doctors",
      post_count: 12,
      scores: scoresOf({ emotion_fear: 0.18, emotion_sadness: 0.09 }),
    },
    {
      author_id: `u_${page}02`,
      population: null,
      post_count: 3,
      scores: scoresOf({ emotion_fear: 0.21, emotion_sadness: 0.17 }),
    },
  ],
  total,
  page,
  page_size: 25,
});

const period = (
  periodStart: string,
  population: string | null,
  scores: Record<string, number>,
  authors = 2,
  posts = 3,
): api.PopulationPeriodScores => ({
  period_start: periodStart,
  population,
  author_count: authors,
  post_count: posts,
  scores: scoresOf(scores),
});
const overTime = (items: api.PopulationPeriodScores[]): api.PopulationScoresOverTime => ({
  aggregation_version: "2",
  provenance: {},
  note: "Provisional.",
  items,
});
// November has no posts, so it is a gap.
const monthly = overTime([
  period("2026-10-01", "Doctors", { emotion_fear: 0.2, sentiment_negative: 0.4 }, 412, 1930),
  period("2026-10-01", "Nurses", { emotion_fear: 0.4, sentiment_negative: 0.5 }),
  period("2026-12-01", "Doctors", { emotion_fear: 0.25, sentiment_negative: 0.3 }),
  period("2026-12-01", "Nurses", { emotion_fear: 0.3, sentiment_negative: 0.6 }),
  period("2026-12-01", null, { emotion_fear: 0.1 }),
]);
const weekly = overTime([
  period("2026-11-30", "Doctors", { emotion_fear: 0.2 }),
  period("2026-12-07", "Doctors", { emotion_fear: 0.3 }),
]);

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/emotions"]}>
          <Routes>
            <Route path="projects/:projectId/emotions" element={<EmotionsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<h1>A run</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const barLabel = (name: string) => screen.findByRole("listitem", { name });

beforeEach(() => {
  mockElementWidths(() => 0);
  vi.mocked(listDatasets).mockReset().mockResolvedValue([covid, pandora]);
  vi.mocked(api.listEmotionRuns).mockReset().mockResolvedValue([newestRun, olderRun]);
  vi.mocked(api.getPopulationScores).mockReset().mockResolvedValue(populationScores);
  vi.mocked(api.getAuthorScores)
    .mockReset()
    .mockImplementation(async (_projectId, _runId, page) => authorsPage(60, page));
  vi.mocked(api.getPopulationScoresOverTime).mockReset().mockResolvedValue(monthly);
  vi.mocked(api.startEmotionRun).mockReset();
});

test("draws each population, and the authors without one, as a series of the chart", async () => {
  renderPage();

  expect(await barLabel("Fear: Doctors 0.2, Nurses 0.4, No population 0.1")).toBeTruthy();
  expect(screen.getByText("Doctors")).toBeTruthy();
  expect(screen.getByText("Nurses")).toBeTruthy();
  expect(screen.getByText("No population")).toBeTruthy();
});

test("says what a score is, and that the rules are provisional", async () => {
  renderPage();

  expect(await screen.findByText(/never a diagnosis of its writer/)).toBeTruthy();
  expect(screen.getByText(/provisional \(version 1\)/)).toBeTruthy();
});

test("the stat cards count the dataset's posts and the run's authors and models", async () => {
  renderPage();

  expect(await screen.findByText("Posts in dataset")).toBeTruthy();
  expect(screen.getByText("812,430")).toBeTruthy();
  expect(screen.getByText("4,125")).toBeTruthy();
  expect(screen.getByText("2,310 Doctors · 1,810 Nurses · 5 No population")).toBeTruthy();
  expect(screen.getByText("Models")).toBeTruthy();
  expect(screen.getByText("2")).toBeTruthy();
  expect(screen.getByText("multilingual-sentiment-base · multilingual-emotions-base")).toBeTruthy();
});

test("the authors table shows each author with its population and post count", async () => {
  renderPage();

  expect(await screen.findByText("u_101")).toBeTruthy();
  const row = screen.getByText("u_102").closest("[role=row]") as HTMLElement;
  expect(within(row).getByText("No population")).toBeTruthy();
  expect(within(row).getByText("0.21")).toBeTruthy();
  expect(vi.mocked(api.getAuthorScores)).toHaveBeenCalledWith(1, 13, 1, 25);
});

test("a dataset without populations shows its authors as All authors", async () => {
  mockElementWidths(() => 1200);
  vi.mocked(listDatasets).mockResolvedValue([
    {
      ...covid,
      report: { ...covid.report, population_counts: null, authors_without_population: null },
    },
  ]);
  const allAuthors = { ...populationScores.items[2], author_count: 905 };
  vi.mocked(api.getPopulationScores).mockResolvedValue({
    ...populationScores,
    items: [allAuthors],
  });
  vi.mocked(api.getAuthorScores).mockResolvedValue({
    ...authorsPage(1),
    items: [authorsPage(1).items[1]],
  });
  renderPage();

  expect(await barLabel("Fear: 0.1")).toBeTruthy();
  expect(screen.getByText("905 All authors")).toBeTruthy();
  expect(await screen.findByText("u_102")).toBeTruthy();
  expect(screen.queryByRole("columnheader", { name: "Population" })).toBeNull();
  expect(screen.queryByText("No population")).toBeNull();
});

test("a run of only the authors without a population names them No population", async () => {
  mockElementWidths(() => 1200);
  vi.mocked(api.getPopulationScores).mockResolvedValue({
    ...populationScores,
    items: [populationScores.items[2]],
  });
  renderPage();

  expect(await screen.findByText("5 No population")).toBeTruthy();
  expect(screen.queryByText(/All authors/)).toBeNull();
});

test("choosing another dataset, run, scores or emotions only redraws and starts no run", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Dataset" });

  await userEvent.click(screen.getByRole("combobox", { name: "Run" }));
  await userEvent.click(screen.getByRole("option", { name: "Run #9 · 1 Dec 2026" }));
  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Sentiment" }));
  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Emotions" }));
  await userEvent.click(screen.getByRole("button", { name: /Choose emotions/ }));
  await userEvent.click(screen.getByRole("button", { name: "Show" }));
  await userEvent.click(screen.getByRole("combobox", { name: "Dataset" }));
  await userEvent.click(screen.getByRole("option", { name: "pandora_v1" }));

  expect(api.startEmotionRun).not.toHaveBeenCalled();
});

test("a previous run loads its own scores", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Run" });

  await userEvent.click(screen.getByRole("combobox", { name: "Run" }));
  await userEvent.click(screen.getByRole("option", { name: "Run #9 · 1 Dec 2026" }));

  expect(await screen.findByText("u_101")).toBeTruthy();
  expect(api.getPopulationScores).toHaveBeenLastCalledWith(1, 9);
  expect(api.getAuthorScores).toHaveBeenLastCalledWith(1, 9, 1, 25);
});

test("the Sentiment view draws the sentiment classes, and its table adds polarity", async () => {
  vi.mocked(api.getAuthorScores).mockResolvedValue({
    ...authorsPage(2),
    items: [
      {
        author_id: "u_1",
        population: "Doctors",
        post_count: 4,
        scores: { polarity: 0.34, sentiment_negative: 0.2 },
      },
    ],
  });
  renderPage();
  await screen.findByRole("combobox", { name: "Scores" });

  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Sentiment" }));

  expect(await barLabel("Negative: Doctors 0.5, Nurses 0.6, No population 0.3")).toBeTruthy();
  expect(screen.getByRole("columnheader", { name: "Polarity" })).toBeTruthy();
  expect(screen.getByText("+0.34")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Choose emotions/ })).toBeNull();
});

test("choosing emotions shows only those, and keeps at least one", async () => {
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Choose emotions · 8 shown" }));
  const dialog = screen.getByRole("dialog", { name: "Choose emotions" });

  for (const box of within(dialog).getAllByRole("checkbox", { checked: true })) {
    await userEvent.click(box);
  }
  expect((within(dialog).getByRole("button", { name: "Show" }) as HTMLButtonElement).disabled).toBe(
    true,
  );
  await userEvent.click(within(dialog).getByRole("checkbox", { name: "Fear" }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Show" }));

  expect(screen.getByRole("button", { name: "Choose emotions · 1 shown" })).toBeTruthy();
  expect(screen.queryByRole("listitem", { name: /^Sadness:/ })).toBeNull();
  expect(screen.getByRole("listitem", { name: /^Fear:/ })).toBeTruthy();
});

test("the next page of authors is page 2 of the API, and page 1 stays until it arrives", async () => {
  renderPage();
  await screen.findByText("u_101");

  await userEvent.click(screen.getByRole("button", { name: "Go to next page" }));

  expect(api.getAuthorScores).toHaveBeenLastCalledWith(1, 13, 2, 25);
  expect(await screen.findByText("u_201")).toBeTruthy();
});

test("while a run is queued or running, it says so and links to the run", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    aRun(14, 2, { status: "running", finished_at: null }),
    newestRun,
  ]);
  renderPage();

  expect(await screen.findByText(/Emotion analysis is running on this dataset/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "View run" }).getAttribute("href")).toBe(
    "/projects/1/runs/14",
  );
  expect(api.getPopulationScores).toHaveBeenCalledWith(1, 13);
});

test("with only a running run, it says scores will come and offers no second run", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    aRun(14, 2, { status: "queued", finished_at: null }),
  ]);
  renderPage();

  expect(await screen.findByText("Scores will appear when the run finishes")).toBeTruthy();
  expect(screen.queryByText("No emotion scores for this dataset yet")).toBeNull();
  expect(api.getPopulationScores).not.toHaveBeenCalled();
});

test("while a run is active the page reloads, and shows its scores once it succeeds", async () => {
  vi.mocked(api.listEmotionRuns)
    .mockResolvedValueOnce([aRun(14, 2, { status: "running", finished_at: null })])
    .mockResolvedValue([aRun(14, 2)]);
  renderPage();
  expect(await screen.findByText("Scores will appear when the run finishes")).toBeTruthy();

  expect(await screen.findByText("u_101")).toBeTruthy();

  expect(api.getPopulationScores).toHaveBeenCalledWith(1, 14);
});

test("the Ekman view warns against comparing one group with another", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Scores" });
  expect(screen.queryByText(/not one group with another/)).toBeNull();

  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Ekman groups" }));

  expect(
    screen.getByText(/Compare a group between populations, not one group with another\./),
  ).toBeTruthy();
});

test("a run that failed shows its error and links to the run", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([
    aRun(14, 2, {
      status: "failed",
      error: { code: "internal_error", message: "The model files were missing." },
    }),
    newestRun,
  ]);
  renderPage();

  expect(await screen.findByText(/The model files were missing/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "View run" }).getAttribute("href")).toBe(
    "/projects/1/runs/14",
  );
});

test.each(["interrupted", "stopped"] as const)(
  "a %s run says so and offers to resume it",
  async (status) => {
    vi.mocked(api.listEmotionRuns).mockResolvedValue([aRun(14, 2, { status })]);
    renderPage();

    expect(
      await screen.findByText(`It was ${status}. Open the run to resume it.`, { exact: false }),
    ).toBeTruthy();
  },
);

test("a dataset without a succeeded run offers to run the analysis", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([newestRun]);
  renderPage();
  await screen.findByRole("combobox", { name: "Dataset" });

  await userEvent.click(screen.getByRole("combobox", { name: "Dataset" }));
  await userEvent.click(screen.getByRole("option", { name: "pandora_v1" }));

  expect(await screen.findByText("No emotion scores for this dataset yet")).toBeTruthy();
  expect(api.getPopulationScores).toHaveBeenCalledTimes(1);
});

test("a project without datasets says so", async () => {
  vi.mocked(listDatasets).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("No datasets yet")).toBeTruthy();
});

test("shows a loading state until the datasets arrive", () => {
  vi.mocked(listDatasets).mockReturnValue(new Promise(() => undefined));
  renderPage();

  expect(screen.queryByText("No datasets yet")).toBeNull();
  expect(screen.queryByRole("combobox", { name: "Dataset" })).toBeNull();
});

test("a failed load says what failed and offers to retry", async () => {
  vi.mocked(api.getPopulationScores).mockRejectedValue(new Error("down"));
  renderPage();

  expect(await screen.findByText(/The emotion scores didn't load/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("Run emotion analysis starts a run on the chosen dataset and opens it", async () => {
  vi.mocked(api.startEmotionRun).mockResolvedValue(aRun(15, 2, { status: "queued" }));
  renderPage();
  await screen.findByRole("combobox", { name: "Dataset" });

  await userEvent.click(screen.getByRole("button", { name: "Run emotion analysis" }));
  const dialog = screen.getByRole("dialog", { name: "Run emotion analysis" });
  expect(within(dialog).getByText(/Posts do not leave the server/)).toBeTruthy();
  expect(within(dialog).queryByRole("combobox", { name: "Model" })).toBeNull();
  await userEvent.click(within(dialog).getByRole("button", { name: "Start run" }));

  expect(api.startEmotionRun).toHaveBeenCalledWith(1, 2);
  expect(await screen.findByRole("heading", { name: "A run" })).toBeTruthy();
});

test("a run refused because too many are active says so in the dialog", async () => {
  vi.mocked(api.startEmotionRun).mockRejectedValue(
    new ApiError(409, { code: "active_job_limit_reached", message: "Too many." }),
  );
  renderPage();
  await screen.findByRole("combobox", { name: "Dataset" });

  await userEvent.click(screen.getByRole("button", { name: "Run emotion analysis" }));
  const dialog = screen.getByRole("dialog", { name: "Run emotion analysis" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Start run" }));

  expect(await within(dialog).findByText(/Too many runs are active/)).toBeTruthy();
});

test("six download links, a CSV and an Excel file for posts, authors and populations", async () => {
  vi.mocked(listDatasets).mockResolvedValue([aDataset(2, "covid_healthcare_workers", 50_000)]);
  renderPage();
  await screen.findByText("u_101");

  const href = (name: string) => screen.getByRole("link", { name }).getAttribute("href");
  const origin = window.location.origin;
  expect(href("Download posts as CSV")).toBe(`${origin}/api/projects/1/jobs/13/results?format=csv`);
  expect(href("Download posts as Excel")).toBe(
    `${origin}/api/projects/1/jobs/13/results?format=xlsx`,
  );
  expect(href("Download authors as CSV")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/authors/download?format=csv`,
  );
  expect(href("Download authors as Excel")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/authors/download?format=xlsx`,
  );
  expect(href("Download populations as CSV")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/populations/download?format=csv`,
  );
  expect(href("Download populations as Excel")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/populations/download?format=xlsx`,
  );
});

test("a file too large for Excel offers only CSV, and says why", async () => {
  vi.mocked(listDatasets).mockResolvedValue([aDataset(2, "huge", 58_824)]);
  vi.mocked(api.getAuthorScores).mockResolvedValue(authorsPage(48_781));
  renderPage();
  await screen.findByText("u_101");

  expect(screen.getByRole("link", { name: "Download posts as CSV" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Download posts as Excel" })).toBeNull();
  expect(screen.getByRole("link", { name: "Download authors as CSV" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Download authors as Excel" })).toBeNull();
  expect(screen.getByRole("link", { name: "Download populations as Excel" })).toBeTruthy();
  expect(
    screen.getAllByText("Too large for an Excel file (over 2,000,000 cells). Download it as CSV."),
  ).toHaveLength(2);
});

const overTimePanel = () => screen.getByRole("tabpanel", { name: "Over time" });
const overTimeCalls = () => vi.mocked(api.getPopulationScoresOverTime).mock.calls;
const fearChart = () => screen.findByRole("img", { name: /^Fear:/ });
/** The stroke of a population's line on a chart. */
const lineColor = (chart: HTMLElement, population: string) =>
  chart.querySelector(`[data-series="${population}"] path`)?.getAttribute("stroke");

async function openOverTime() {
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 600));
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "Over time" }));
}

async function chooseResolution(name: string) {
  await userEvent.click(screen.getByRole("combobox", { name: "Resolution" }));
  await userEvent.click(screen.getByRole("option", { name }));
}

const setDate = (label: "From" | "To", value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
/** Longer than the pause after which the dates typed apply. */
const afterDatesApply = () => act(() => new Promise((resolve) => setTimeout(resolve, 700)));
const lastOverTimeQuery = (query: api.OverTimeQuery) =>
  waitFor(() => expect(api.getPopulationScoresOverTime).toHaveBeenLastCalledWith(1, 13, query));

test("scores over time load only when their tab opens, by month, a line per population", async () => {
  renderPage();
  await screen.findByText("u_101");
  expect(api.getPopulationScoresOverTime).not.toHaveBeenCalled();
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 600));

  await userEvent.click(screen.getByRole("tab", { name: "Over time" }));

  const chart = await fearChart();
  expect(chart.getAttribute("aria-label")).toBe(
    "Fear: Doctors, Nurses, No population, Oct 2026 to Dec 2026",
  );
  expect(chart.querySelectorAll("[data-series]")).toHaveLength(3);
  expect(api.getPopulationScoresOverTime).toHaveBeenCalledWith(1, 13, { resolution: "month" });
  expect(screen.queryByRole("heading", { name: "Scores by population" })).toBeNull();
  expect(screen.getByText(/Periods are in UTC, and weeks start on Monday/)).toBeTruthy();
});

test("a period with no posts is a gap, and the tooltip says so", async () => {
  await openOverTime();
  const chart = await fearChart();

  chart.focus();
  fireEvent.keyDown(chart, { key: "ArrowRight" });
  expect((await screen.findByRole("tooltip")).textContent).toContain(
    "Doctors: 0.20 · 412 authors · 1,930 posts",
  );
  fireEvent.keyDown(chart, { key: "ArrowRight" });

  const tooltip = screen.getByRole("tooltip");
  expect(tooltip.textContent).toContain("Nov 2026");
  expect(tooltip.textContent).toContain("Doctors: no posts");
});

test("the Overall tab is unchanged, and comes back as it was", async () => {
  await openOverTime();
  await fearChart();

  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));

  expect(await barLabel("Fear: Doctors 0.2, Nurses 0.4, No population 0.1")).toBeTruthy();
  expect(screen.queryByRole("img", { name: /^Fear:/ })).toBeNull();
});

test("resolution, From and To load again with them, and never start a run", async () => {
  await openOverTime();
  await fearChart();

  await chooseResolution("Week");
  expect(api.getPopulationScoresOverTime).toHaveBeenLastCalledWith(1, 13, { resolution: "week" });
  setDate("From", "2026-12-01");
  await lastOverTimeQuery({ resolution: "week", from: "2026-12-01" });
  setDate("To", "2026-12-31");
  await lastOverTimeQuery({ resolution: "week", from: "2026-12-01", to: "2026-12-31" });

  expect(api.startEmotionRun).not.toHaveBeenCalled();
});

test("To before From says so and asks for nothing", async () => {
  await openOverTime();
  await fearChart();
  setDate("From", "2026-12-10");
  await lastOverTimeQuery({ resolution: "month", from: "2026-12-10" });
  const calls = overTimeCalls().length;

  setDate("To", "2026-12-01");

  expect(screen.getByText("Choose a date on or after From.")).toBeTruthy();
  expect(screen.queryByRole("img", { name: /^Fear:/ })).toBeNull();
  await afterDatesApply();
  expect(overTimeCalls()).toHaveLength(calls);
});

test("a date applies once it stops changing, not at each year typed on the way", async () => {
  await openOverTime();
  await fearChart();

  for (const year of ["0002", "0020", "0202", "2026"]) setDate("From", `${year}-12-09`);

  await lastOverTimeQuery({ resolution: "month", from: "2026-12-09" });
  expect(overTimeCalls().map(([, , query]) => query.from)).toEqual([undefined, "2026-12-09"]);
});

test("the scores, the chosen emotions and the populations shown ask for nothing new", async () => {
  await openOverTime();
  await fearChart();
  const calls = overTimeCalls().length;

  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Sentiment" }));
  expect(await screen.findByRole("img", { name: /^Negative:/ })).toBeTruthy();
  expect(screen.queryByRole("img", { name: /^Polarity:/ })).toBeNull();
  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Ekman groups" }));
  expect(within(overTimePanel()).getByText(/not one group with another/)).toBeTruthy();
  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Emotions" }));
  await userEvent.click(screen.getByRole("button", { name: /Choose emotions/ }));
  await userEvent.click(screen.getByRole("button", { name: "Show" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses" }));

  expect((await fearChart()).getAttribute("aria-label")).toBe(
    "Fear: Doctors, No population, Oct 2026 to Dec 2026",
  );
  expect(overTimeCalls()).toHaveLength(calls);
});

test("hiding a population keeps the others' colours", async () => {
  await openOverTime();
  const before = lineColor(await fearChart(), "Nurses");

  await userEvent.click(screen.getByRole("checkbox", { name: "Doctors" }));

  const chart = await fearChart();
  expect(lineColor(chart, "Doctors")).toBeUndefined();
  expect(lineColor(chart, "Nurses")).toBe(before);
});

test("with every population hidden, it asks to choose one", async () => {
  await openOverTime();
  await fearChart();

  for (const name of ["Doctors", "Nurses", "No population"]) {
    await userEvent.click(screen.getByRole("checkbox", { name }));
  }

  expect(screen.getByText("Choose at least one population to show.")).toBeTruthy();
  expect(screen.queryByRole("img", { name: /^Fear:/ })).toBeNull();
});

test("a slow answer for an earlier resolution never replaces the current one", async () => {
  let answerMonthly: (data: api.PopulationScoresOverTime) => void = () => undefined;
  vi.mocked(api.getPopulationScoresOverTime).mockImplementation((_projectId, _runId, query) =>
    query.resolution === "month"
      ? new Promise((resolve) => (answerMonthly = resolve))
      : Promise.resolve(weekly),
  );
  await openOverTime();

  await chooseResolution("Week");
  const chart = await fearChart();
  expect(chart.getAttribute("aria-label")).toBe(
    "Fear: Doctors, Week of 30 Nov 2026 to Week of 7 Dec 2026",
  );
  await act(async () => answerMonthly(monthly));

  expect((await fearChart()).getAttribute("aria-label")).toBe(
    "Fear: Doctors, Week of 30 Nov 2026 to Week of 7 Dec 2026",
  );
});

test("loads first with a loading state, then keeps the charts while the next loads", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockReturnValueOnce(new Promise(() => undefined));
  await openOverTime();
  expect(await screen.findByText("Loading…")).toBeTruthy();

  vi.mocked(api.getPopulationScoresOverTime).mockReturnValue(new Promise(() => undefined));
  await chooseResolution("Year");
  await chooseResolution("Month");
  expect(await screen.findByText("Loading…")).toBeTruthy();
});

test("while new periods load, the previous charts stay with a loading line", async () => {
  await openOverTime();
  await fearChart();
  vi.mocked(api.getPopulationScoresOverTime).mockReturnValue(new Promise(() => undefined));

  await chooseResolution("Day");

  expect(screen.getByRole("progressbar", { name: "Loading the new periods" })).toBeTruthy();
  expect(screen.getByRole("img", { name: /^Fear:.*Oct 2026 to Dec 2026$/ })).toBeTruthy();
});

test("dates with no posts say so, and Clear dates shows every period again", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockImplementation(
    async (_projectId, _runId, query) => (query.from ? overTime([]) : monthly),
  );
  await openOverTime();
  await fearChart();

  setDate("From", "2026-12-01");
  setDate("To", "2026-12-31");

  expect(await screen.findByText("No posts between 1 Dec 2026 and 31 Dec 2026")).toBeTruthy();
  await userEvent.click(
    within(screen.getByRole("status")).getByRole("button", { name: "Clear dates" }),
  );
  expect(await fearChart()).toBeTruthy();
  expect((screen.getByLabelText("From") as HTMLInputElement).value).toBe("");
});

test("a run with no posts at all says so", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(overTime([]));
  await openOverTime();

  expect(await screen.findByText("No posts in this run")).toBeTruthy();
});

test("an error says what went wrong and offers to retry", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockRejectedValue(
    new ApiError(409, { code: "job_not_finished", message: "Not finished." }),
  );
  await openOverTime();

  expect(await screen.findByText(/This run hasn't finished yet/)).toBeTruthy();
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(monthly);
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await fearChart()).toBeTruthy();
});

test("the downloads hold the resolution and dates on screen, and say they hold everything", async () => {
  await openOverTime();
  await fearChart();
  await chooseResolution("Week");
  setDate("From", "2026-12-01");
  await screen.findByText(/by week, from 1 Dec 2026/);

  const href = (name: string) => screen.getByRole("link", { name }).getAttribute("href");
  const path = `${window.location.origin}/api/projects/1/emotions/runs/13/populations/over-time/download`;
  expect(href("Download scores over time as CSV")).toBe(
    `${path}?format=csv&resolution=week&from=2026-12-01`,
  );
  expect(href("Download scores over time as Excel")).toBe(
    `${path}?format=xlsx&resolution=week&from=2026-12-01`,
  );
  expect(screen.getByText(/Holds every score and every population/)).toBeTruthy();
});

test("scores over time too large for Excel offer only CSV", async () => {
  const row = period("2026-12-01", "Doctors", { emotion_fear: 0.2 });
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(
    overTime(Array.from({ length: 47_620 }, () => row)),
  );
  await openOverTime();
  await fearChart();

  expect(screen.getByRole("link", { name: "Download scores over time as CSV" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Download scores over time as Excel" })).toBeNull();
  expect(within(overTimePanel()).getByText(/Too large for an Excel file/)).toBeTruthy();
});

test("switching tabs keeps each one as it was: the authors' page, the resolution", async () => {
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 600));
  renderPage();
  await screen.findByText("u_101");
  await userEvent.click(screen.getByRole("button", { name: "Go to next page" }));
  expect(await screen.findByText("u_201")).toBeTruthy();

  await userEvent.click(screen.getByRole("tab", { name: "Over time" }));
  await fearChart();
  await chooseResolution("Year");
  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));

  expect(screen.getByText("u_201")).toBeTruthy();
  expect(api.getAuthorScores).toHaveBeenLastCalledWith(1, 13, 2, 25);
  await userEvent.click(screen.getByRole("tab", { name: "Over time" }));
  expect(screen.getByRole("combobox", { name: "Resolution" }).textContent).toBe("Year");
  expect(api.getPopulationScoresOverTime).toHaveBeenLastCalledWith(1, 13, { resolution: "year" });
});

test("From and To set the axis, so months without posts at either end are gaps", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockImplementation(
    async (_projectId, _runId, query) =>
      query.from ? overTime([period("2026-03-01", "Doctors", { emotion_fear: 0.2 })]) : monthly,
  );
  await openOverTime();
  await fearChart();

  setDate("From", "2026-01-01");
  setDate("To", "2026-06-30");

  await waitFor(async () =>
    expect((await fearChart()).getAttribute("aria-label")).toBe(
      "Fear: Doctors, Jan 2026 to Jun 2026",
    ),
  );
});

test("a far-off From, as a year read while it is typed, leaves the axis on the posts", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockImplementation(
    async (_projectId, _runId, query) =>
      query.from
        ? overTime([
            period("2026-12-01", "Doctors", { emotion_fear: 0.2 }),
            period("2026-12-03", "Doctors", { emotion_fear: 0.3 }),
          ])
        : weekly,
  );
  await openOverTime();
  await chooseResolution("Day");
  await fearChart();

  setDate("From", "0002-01-01");
  await lastOverTimeQuery({ resolution: "day", from: "0002-01-01" });

  await waitFor(async () =>
    expect((await fearChart()).getAttribute("aria-label")).toBe(
      "Fear: Doctors, 1 Dec 2026 to 3 Dec 2026",
    ),
  );
});

test("a period cut by From is marked partial", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockImplementation(
    async (_projectId, _runId, query) =>
      query.from
        ? overTime([
            period("2026-12-01", "Doctors", { emotion_fear: 0.25 }),
            period("2027-01-01", "Doctors", { emotion_fear: 0.3 }),
          ])
        : monthly,
  );
  await openOverTime();
  await fearChart();

  setDate("From", "2026-12-10");
  await waitFor(async () =>
    expect((await fearChart()).getAttribute("aria-label")).toBe(
      "Fear: Doctors, Dec 2026 · partial to Jan 2027",
    ),
  );
  const chart = await fearChart();
  chart.focus();
  fireEvent.keyDown(chart, { key: "ArrowRight" });

  expect((await screen.findByRole("tooltip")).textContent).toContain("Dec 2026 · partial");
});

test("more than 366 periods suggest a longer resolution", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(
    overTime([
      period("2025-01-01", "Doctors", { emotion_fear: 0.2 }),
      period("2026-02-04", "Doctors", { emotion_fear: 0.3 }),
    ]),
  );
  await openOverTime();
  await chooseResolution("Day");
  await fearChart();

  expect(
    await within(overTimePanel()).findByText(
      "400 days on each chart. Week or Month is easier to read.",
    ),
  ).toBeTruthy();
});

const axisLabels = (chart: HTMLElement) =>
  Array.from(
    chart.parentElement?.querySelectorAll("[data-axis-label]") ?? [],
    (label) => label.textContent,
  );

test("days name their year only when the chart spans more than one", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockImplementation(
    async (_projectId, _runId, query) =>
      query.resolution === "day"
        ? overTime([
            period("2025-12-31", "Doctors", { emotion_fear: 0.2 }),
            period("2026-01-01", "Doctors", { emotion_fear: 0.3 }),
          ])
        : weekly,
  );
  await openOverTime();
  await chooseResolution("Week");
  await waitFor(async () => expect(axisLabels(await fearChart())).toEqual(["30 Nov", "7 Dec"]));

  await chooseResolution("Day");

  await waitFor(async () =>
    expect(axisLabels(await fearChart())).toEqual(["31 Dec 2025", "1 Jan 2026"]),
  );
});
