import { ThemeProvider } from "@mui/material/styles";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, onTestFinished, test, vi } from "vitest";

import { ApiError } from "../../../api/client";
import { POPULATION_COLORS, theme, tokens } from "../../../design-system/theme";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { mockElementWidths } from "../../../shared/mockElementWidths";
import { getRun, type RunDetail } from "../../../shared/runs";
import { useLoad } from "../../../shared/useLoad";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import * as api from "../api";
import * as png from "../figures/png";
import { EmotionResultsPage } from "./EmotionResultsPage";

vi.mock("../../../shared/datasets", () => ({ listDatasets: vi.fn() }));
vi.mock("../../../shared/runs", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../shared/runs")>()),
  getRun: vi.fn(),
}));
vi.mock("../figures/png", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../figures/png")>();
  return {
    ...actual,
    fitsInCanvas: vi.fn(actual.fitsInCanvas),
    // jsdom draws no images, so the PNG is checked on its own, in png.test.ts.
    svgToPng: vi.fn(async () => new Blob(["png"], { type: "image/png" })),
  };
});
vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    getPopulationScores: vi.fn(),
    getPostDays: vi.fn(),
    getAuthorScores: vi.fn(),
    getPopulationScoresOverTime: vi.fn(),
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

const aRun = (id: number, datasetId: number, overrides: Partial<RunDetail> = {}): RunDetail => ({
  id,
  project_id: 1,
  type: "emotions",
  title: "Emotions · covid_healthcare_workers",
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
  attempts: [],
  running_seconds: 10740,
  can_delete: true,
  own_parameters: null,
  ...overrides,
});
const newestRun = aRun(13, 2);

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
  weighting: "author",
  post_count: 18240,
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
  weighting: "author",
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

function renderPage(runId = 13, search = "") {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={[`/projects/1/emotions/${runId}${search}`]}>
          <Routes>
            <Route path="projects/:projectId/emotions" element={<h1>Emotion runs</h1>} />
            <Route path="projects/:projectId/emotions/:runId" element={<EmotionResultsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<h1>A run</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const barLabel = (name: string) => screen.findByRole("listitem", { name });

async function openOverall(runId = 13) {
  renderPage(runId);
  await userEvent.click(await screen.findByRole("tab", { name: "Overall" }));
}
const overallPanel = () => screen.getByRole("tabpanel", { name: "Overall" });

beforeEach(() => {
  mockElementWidths(() => 0);
  vi.mocked(listDatasets).mockReset().mockResolvedValue([covid, pandora]);
  vi.mocked(getRun).mockReset().mockResolvedValue(newestRun);
  vi.mocked(api.getPopulationScores).mockReset().mockResolvedValue(populationScores);
  vi.mocked(api.getPostDays)
    .mockReset()
    .mockResolvedValue({ first_post_day: "2025-01-01", last_post_day: "2027-01-31" });
  vi.mocked(api.getAuthorScores)
    .mockReset()
    .mockImplementation(async (_projectId, _runId, page) => authorsPage(60, page));
  vi.mocked(api.getPopulationScoresOverTime).mockReset().mockResolvedValue(monthly);
  vi.mocked(png.svgToPng).mockClear();
  vi.mocked(png.fitsInCanvas).mockClear();
});

test("draws each population, and the authors without one, as a series of the chart", async () => {
  await openOverall();

  expect(await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10")).toBeTruthy();
  expect(within(overallPanel()).getByRole("checkbox", { name: "Doctors" })).toBeTruthy();
  expect(within(overallPanel()).getByRole("checkbox", { name: "Nurses" })).toBeTruthy();
  expect(within(overallPanel()).getByRole("checkbox", { name: "No population" })).toBeTruthy();
});

test("says what a score is, and that the rules are provisional", async () => {
  renderPage();

  expect(await screen.findByText(/never a diagnosis of its writer/)).toBeTruthy();
  expect(screen.getByText(/provisional \(version 1\)/)).toBeTruthy();
});

test("the stat cards count the run's posts, authors and models", async () => {
  renderPage();

  expect(await screen.findByText("Posts analyzed")).toBeTruthy();
  expect(screen.getByText("18,240")).toBeTruthy();
  expect(screen.getByText("4,125")).toBeTruthy();
  expect(screen.getByText("2,310 Doctors · 1,810 Nurses · 5 No population")).toBeTruthy();
  expect(screen.getByText("Models")).toBeTruthy();
  expect(screen.getByText("2")).toBeTruthy();
  expect(screen.getByText("multilingual-sentiment-base · multilingual-emotions-base")).toBeTruthy();
});

test("the authors table shows each author with its population and post count", async () => {
  await openOverall();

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
  await openOverall();

  expect(await barLabel("Fear: 0.10")).toBeTruthy();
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

test("a link to a run opens that run's scores, with breadcrumbs back to the list", async () => {
  vi.mocked(getRun).mockResolvedValue(aRun(9, 2, { finished_at: "2026-12-01T12:00:00Z" }));
  await openOverall(9);

  expect(await screen.findByText("u_101")).toBeTruthy();
  expect(getRun).toHaveBeenCalledWith(1, 9);
  expect(api.getPopulationScores).toHaveBeenCalledWith(1, 9, "author");
  expect(api.getAuthorScores).toHaveBeenCalledWith(1, 9, 1, 25);
  expect(screen.getByRole("heading", { name: "covid_healthcare_workers" })).toBeTruthy();
  expect(screen.getByText("Run #9 · finished 1 Dec 2026")).toBeTruthy();
  expect(screen.getByRole("navigation", { name: "Breadcrumb" }).textContent).toBe(
    "Emotions / covid_healthcare_workers · Run #9",
  );

  await userEvent.click(screen.getByRole("link", { name: "Emotions" }));
  expect(await screen.findByRole("heading", { name: "Emotion runs" })).toBeTruthy();
});

test("the run is chosen by its link, so there is no Dataset or Run picker", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Scores" });

  expect(screen.queryByRole("combobox", { name: "Dataset" })).toBeNull();
  expect(screen.queryByRole("combobox", { name: "Run" })).toBeNull();
});

test("choosing other scores or emotions only redraws, and loads no other scores", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Scores" });

  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Sentiment" }));
  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Emotions" }));
  await userEvent.click(screen.getByRole("button", { name: /Choose emotions/ }));
  await userEvent.click(screen.getByRole("button", { name: "Show" }));

  expect(api.getPopulationScores).toHaveBeenCalledTimes(1);
});

test.each(["queued", "running", "failed", "interrupted", "stopped", "cancelled"] as const)(
  "a %s run has no scores yet, so its link opens its run page",
  async (status) => {
    vi.mocked(getRun).mockResolvedValue(aRun(14, 2, { status, finished_at: null }));
    renderPage(14);

    expect(await screen.findByRole("heading", { name: "A run" })).toBeTruthy();
    expect(api.getPopulationScores).not.toHaveBeenCalled();
  },
);

/** A page that loads run 13 as the run page does, then links to its scores. */
function RunSeenWhileRunning() {
  const { load } = useLoad(["run", 1, 13], () => getRun(1, 13));
  return load.state === "done" ? <Link to="/projects/1/emotions/13">Scores</Link> : null;
}

test("a run cached while it ran opens its scores once it has succeeded", async () => {
  vi.mocked(getRun).mockResolvedValueOnce(aRun(13, 2, { status: "running", finished_at: null }));
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/runs/13"]}>
          <Routes>
            <Route path="projects/:projectId/emotions/:runId" element={<EmotionResultsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<RunSeenWhileRunning />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );

  await userEvent.click(await screen.findByRole("link", { name: "Scores" }));

  expect(await screen.findByRole("heading", { name: "covid_healthcare_workers" })).toBeTruthy();
  expect(getRun).toHaveBeenCalledTimes(2);
});

test("a run of another analysis, or of another project, is not found", async () => {
  vi.mocked(getRun).mockResolvedValue(aRun(14, 2, { type: "questionnaire" }));
  const { unmount } = renderPage(14);
  expect(await screen.findByText("Run not found")).toBeTruthy();
  expect(api.getPopulationScores).not.toHaveBeenCalled();
  unmount();

  vi.mocked(getRun).mockRejectedValue(
    new ApiError(404, { code: "job_not_found", message: "No such job." }),
  );
  renderPage(15);
  expect(await screen.findByText(/This project has no emotion run #15/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("a run whose dataset was deleted says so", async () => {
  vi.mocked(listDatasets).mockResolvedValue([pandora]);
  renderPage();

  expect(await screen.findByText(/no longer in this project/)).toBeTruthy();
  expect(api.getPopulationScores).not.toHaveBeenCalled();
});

test("shows a loading state until the run arrives", () => {
  vi.mocked(getRun).mockReturnValue(new Promise(() => undefined));
  renderPage();

  expect(screen.getByText("Loading…")).toBeTruthy();
  expect(screen.queryByRole("combobox", { name: "Scores" })).toBeNull();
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
  await openOverall();
  await screen.findByRole("combobox", { name: "Scores" });

  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Sentiment" }));

  expect(await barLabel("Negative: Doctors 0.50, Nurses 0.60, No population 0.30")).toBeTruthy();
  expect(screen.getByRole("columnheader", { name: "Polarity" })).toBeTruthy();
  expect(screen.getByText("+0.34")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Choose emotions/ })).toBeNull();
});

test("choosing emotions shows only those, and keeps at least one", async () => {
  await openOverall();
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
  await openOverall();
  await screen.findByText("u_101");

  await userEvent.click(screen.getByRole("button", { name: "Go to next page" }));

  expect(api.getAuthorScores).toHaveBeenLastCalledWith(1, 13, 2, 25);
  expect(await screen.findByText("u_201")).toBeTruthy();
});

test("the Ekman view warns against comparing one group with another", async () => {
  await openOverall();
  expect(screen.queryByText(/not one group with another/)).toBeNull();

  await userEvent.click(screen.getByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name: "Ekman groups" }));

  expect(
    within(overallPanel()).getByText(
      /Compare a group between populations, not one group with another\./,
    ),
  ).toBeTruthy();
});

test("a failed load says what failed and offers to retry", async () => {
  vi.mocked(api.getPopulationScores).mockRejectedValue(new Error("down"));
  renderPage();

  expect(await screen.findByText(/The emotion scores didn't load/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("six download links, a CSV and an Excel file for posts, authors and populations", async () => {
  vi.mocked(listDatasets).mockResolvedValue([aDataset(2, "covid_healthcare_workers", 50_000)]);
  await openOverall();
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
    `${origin}/api/projects/1/emotions/runs/13/populations/download?format=csv&weighting=author`,
  );
  expect(href("Download populations as Excel")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/populations/download?format=xlsx&weighting=author`,
  );
});

test("a file too large for Excel offers only CSV, and says why", async () => {
  vi.mocked(api.getPopulationScores).mockResolvedValue({ ...populationScores, post_count: 58_824 });
  vi.mocked(api.getAuthorScores).mockResolvedValue(authorsPage(48_781));
  await openOverall();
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
  await screen.findByRole("tab", { name: "Over time", selected: true });
}

async function chooseResolution(name: string) {
  await userEvent.click(screen.getByRole("combobox", { name: "Resolution" }));
  await userEvent.click(screen.getByRole("option", { name }));
}

/** The date field's input, which holds the date as the field writes it. */
const dateInput = (label: "From" | "To") =>
  screen.getByRole("group", { name: label }).querySelector("input") as HTMLInputElement;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/**
 * Types YYYY-MM-DD as the field writes it, "2026-03-01" as "01 Mar 2026", even a day that
 * doesn't exist; other text as it is.
 */
const setDate = (label: "From" | "To", text: string) => {
  const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  const value = parts ? `${parts[3]} ${MONTHS[Number(parts[2]) - 1]} ${parts[1]}` : text;
  fireEvent.change(dateInput(label), { target: { value } });
};
/** Longer than the pause after which the dates typed apply. */
const afterDatesApply = () => act(() => new Promise((resolve) => setTimeout(resolve, 700)));
const lastOverTimeQuery = (query: Omit<api.OverTimeQuery, "weighting">) =>
  waitFor(() =>
    expect(api.getPopulationScoresOverTime).toHaveBeenLastCalledWith(1, 13, {
      ...query,
      weighting: "author",
    }),
  );

test("Over time is the first tab and loads with the page, by month, a line per population", async () => {
  await openOverTime();

  expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
    "Over time",
    "Overall",
  ]);
  const chart = await fearChart();
  expect(chart.getAttribute("aria-label")).toBe(
    "Fear: Doctors, Nurses, No population, Oct 2026 to Dec 2026",
  );
  expect(chart.querySelectorAll("[data-series]")).toHaveLength(3);
  expect(api.getPopulationScoresOverTime).toHaveBeenCalledWith(1, 13, {
    resolution: "month",
    weighting: "author",
  });
  expect(screen.queryByRole("heading", { name: "Scores by population" })).toBeNull();
  expect(screen.getByText(/Periods are in UTC, and weeks start on Monday/)).toBeTruthy();
});

test("Overall loads its authors only when its tab opens", async () => {
  await openOverTime();
  await fearChart();
  expect(api.getAuthorScores).not.toHaveBeenCalled();

  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));

  expect(await screen.findByText("u_101")).toBeTruthy();
  expect(api.getAuthorScores).toHaveBeenCalledWith(1, 13, 1, 25);
});

test("the Overall axis ends just above the highest bar shown, not at 1", async () => {
  await openOverall();
  await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10");

  expect(within(overallPanel()).getByText("0.4")).toBeTruthy();
  expect(within(overallPanel()).queryByText("1")).toBeNull();
  await userEvent.click(within(overallPanel()).getByRole("checkbox", { name: "Nurses" }));

  expect(within(overallPanel()).getByText("0.3")).toBeTruthy();
  expect(within(overallPanel()).queryByText("0.4")).toBeNull();
});

test("each choice of scores says what its scores are", async () => {
  renderPage();
  const scores = await screen.findByRole("combobox", { name: "Scores" });
  expect(scores.getAttribute("aria-describedby")).toBeTruthy();
  expect(screen.getByText(/The model's emotions, each 0 to 1/)).toBeTruthy();

  await userEvent.click(scores);
  await userEvent.click(screen.getByRole("option", { name: "Ekman groups" }));
  expect(screen.getByText(/Ekman's six basic emotions, and neutral/)).toBeTruthy();
  await userEvent.click(scores);
  await userEvent.click(screen.getByRole("option", { name: "Sentiment" }));
  expect(screen.getByText(/in each post they add up to 1/)).toBeTruthy();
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

  expect(await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10")).toBeTruthy();
  expect(screen.queryByRole("img", { name: /^Fear:/ })).toBeNull();
});

test("resolution, From and To load again with them", async () => {
  await openOverTime();
  await fearChart();

  await chooseResolution("Week");
  expect(api.getPopulationScoresOverTime).toHaveBeenLastCalledWith(1, 13, {
    resolution: "week",
    weighting: "author",
  });
  setDate("From", "2026-12-01");
  await lastOverTimeQuery({ resolution: "week", from: "2026-12-01" });
  setDate("To", "2026-12-31");
  await lastOverTimeQuery({ resolution: "week", from: "2026-12-01", to: "2026-12-31" });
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

test("dates with no posts say so, and Reset to all dates shows every period again", async () => {
  vi.mocked(api.getPopulationScoresOverTime).mockImplementation(
    async (_projectId, _runId, query) => (query.from ? overTime([]) : monthly),
  );
  await openOverTime();
  await fearChart();

  setDate("From", "2026-12-01");
  setDate("To", "2026-12-31");

  expect(await screen.findByText("No posts between 1 Dec 2026 and 31 Dec 2026")).toBeTruthy();
  await userEvent.click(
    within(screen.getByRole("status")).getByRole("button", { name: "Reset to all dates" }),
  );
  expect(await fearChart()).toBeTruthy();
  expect(dateValue("From")).toBe("01 Jan 2025");
  expect(dateValue("To")).toBe("31 Jan 2027");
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
    `${path}?format=csv&resolution=week&from=2026-12-01&weighting=author`,
  );
  expect(href("Download scores over time as Excel")).toBe(
    `${path}?format=xlsx&resolution=week&from=2026-12-01&weighting=author`,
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

test("switching tabs keeps each one as it was: the resolution, the authors' page", async () => {
  await openOverTime();
  await fearChart();
  await chooseResolution("Year");

  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));
  await screen.findByText("u_101");
  await userEvent.click(screen.getByRole("button", { name: "Go to next page" }));
  expect(await screen.findByText("u_201")).toBeTruthy();
  await userEvent.click(screen.getByRole("tab", { name: "Over time" }));

  expect(screen.getByRole("combobox", { name: "Resolution" }).textContent).toBe("Year");
  expect(api.getPopulationScoresOverTime).toHaveBeenLastCalledWith(1, 13, {
    resolution: "year",
    weighting: "author",
  });
  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));
  expect(screen.getByText("u_201")).toBeTruthy();
  expect(api.getAuthorScores).toHaveBeenLastCalledWith(1, 13, 2, 25);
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

test("a date outside the run's data says so and asks for nothing", async () => {
  await openOverTime();
  await fearChart();
  const calls = overTimeCalls().length;

  setDate("From", "2024-12-31");

  expect(screen.getByText("Choose a date from 1 Jan 2025 to 31 Jan 2027.")).toBeTruthy();
  expect(screen.queryByRole("img", { name: /^Fear:/ })).toBeNull();
  await afterDatesApply();
  expect(overTimeCalls()).toHaveLength(calls);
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

const postWeighted: api.PopulationScoresList = {
  ...populationScores,
  aggregation_version: "3",
  weighting: "post",
  items: populationScores.items.map((item) => ({
    ...item,
    scores: { ...item.scores, emotion_fear: item.scores.emotion_fear + 0.05 },
  })),
};

async function chooseWeighting(name: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: "Weighting" }));
  await userEvent.click(screen.getByRole("option", { name }));
}

test("each author counts once by default, and the address can ask for each post", async () => {
  renderPage();
  const weighting = await screen.findByRole("combobox", { name: "Weighting" });
  expect(weighting.textContent).toBe("Each author counts once");
  expect(screen.getByText(/the mean of its authors' means; each author counts once/)).toBeTruthy();
  expect(api.getPopulationScores).toHaveBeenCalledWith(1, 13, "author");
});

test("?weighting=post loads each post counting once, on both tabs", async () => {
  vi.mocked(api.getPopulationScores).mockResolvedValue(postWeighted);
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue({ ...monthly, weighting: "post" });
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 600));
  renderPage(13, "?weighting=post");

  expect((await screen.findByRole("combobox", { name: "Weighting" })).textContent).toBe(
    "Each post counts once",
  );
  await fearChart();
  expect(api.getPopulationScores).toHaveBeenCalledWith(1, 13, "post");
  expect(api.getPopulationScoresOverTime).toHaveBeenCalledWith(1, 13, {
    resolution: "month",
    weighting: "post",
  });
  expect(within(overTimePanel()).getByText(/of a population's posts in that period/)).toBeTruthy();
  expect(screen.getByText(/provisional \(version 3\)/)).toBeTruthy();

  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));
  expect(await barLabel("Fear: Doctors 0.25, Nurses 0.45, No population 0.15")).toBeTruthy();
  expect(within(overallPanel()).getByText(/mean score of a population's posts/)).toBeTruthy();
});

test("switching the weighting reloads both tabs and keeps the resolution", async () => {
  vi.mocked(api.getPopulationScores).mockImplementation(async (_projectId, _runId, weighting) =>
    weighting === "post" ? postWeighted : populationScores,
  );
  await openOverTime();
  await fearChart();
  await chooseResolution("Year");

  await chooseWeighting("Each post counts once");

  await lastOverTimeQueryWith({ resolution: "year", weighting: "post" });
  expect(api.getPopulationScores).toHaveBeenLastCalledWith(1, 13, "post");
  expect(screen.getByRole("combobox", { name: "Resolution" }).textContent).toBe("Year");
  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));
  expect(await barLabel("Fear: Doctors 0.25, Nurses 0.45, No population 0.15")).toBeTruthy();

  await chooseWeighting("Each author counts once");
  expect(await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10")).toBeTruthy();
});

test("the run's post days load once, not again on each weighting switch", async () => {
  vi.mocked(api.getPopulationScores).mockImplementation(async (_projectId, _runId, weighting) =>
    weighting === "post" ? postWeighted : populationScores,
  );
  await openOverTime();
  await fearChart();

  await chooseWeighting("Each post counts once");
  await waitFor(() => expect(api.getPopulationScores).toHaveBeenLastCalledWith(1, 13, "post"));
  await chooseWeighting("Each author counts once");
  await lastOverTimeQueryWith({ resolution: "month", weighting: "author" });

  expect(api.getPostDays).toHaveBeenCalledTimes(1);
  expect(api.getPostDays).toHaveBeenCalledWith(1, 13);
  expect(screen.getByText("Run data: 1 Jan 2025 – 31 Jan 2027 (UTC)")).toBeTruthy();
});

test("when the run's post days don't load, the page says so and can retry", async () => {
  vi.mocked(api.getPostDays).mockRejectedValueOnce(new Error("down"));
  renderPage();

  expect(await screen.findByText(/The run's dates didn't load/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Run data: 1 Jan 2025 – 31 Jan 2027 (UTC)")).toBeTruthy();
});

const lastOverTimeQueryWith = (query: api.OverTimeQuery) =>
  waitFor(() => expect(api.getPopulationScoresOverTime).toHaveBeenLastCalledWith(1, 13, query));

test("the download links carry the weighting on screen", async () => {
  vi.mocked(api.getPopulationScores).mockResolvedValue(postWeighted);
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue({ ...monthly, weighting: "post" });
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 600));
  renderPage(13, "?weighting=post");
  await fearChart();

  const href = (name: string) => screen.getByRole("link", { name }).getAttribute("href");
  expect(href("Download scores over time as CSV")).toMatch(/&weighting=post$/);
  await userEvent.click(screen.getByRole("tab", { name: "Overall" }));
  await screen.findByText("u_101");
  expect(href("Download populations as CSV")).toMatch(
    /populations\/download\?format=csv&weighting=post$/,
  );
  expect(href("Download authors as CSV")).not.toMatch(/weighting/);
  expect(screen.getByText("Each population's mean of its posts, each counted once")).toBeTruthy();
});

test("a population keeps its colour in a run limited to some populations", async () => {
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 600));
  const { unmount } = renderPage();
  const fullRun = await fearChart();
  const nurses = lineColor(fullRun, "Nurses");
  const nobody = lineColor(fullRun, "No population");
  const doctors = lineColor(fullRun, "Doctors");
  unmount();

  vi.mocked(api.getPopulationScores).mockResolvedValue({
    ...populationScores,
    items: [populationScores.items[1], populationScores.items[2]],
  });
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(
    overTime([
      period("2026-12-01", "Nurses", { emotion_fear: 0.3 }),
      period("2026-12-01", null, {}),
    ]),
  );
  renderPage();
  const limitedRun = await fearChart();

  expect(lineColor(limitedRun, "Nurses")).toBe(nurses);
  expect(lineColor(limitedRun, "No population")).toBe(nobody);
  expect(nurses).not.toBe(doctors);
});

test("five or more populations all have a colour", async () => {
  const names = ["A1", "B2", "C3", "D4", "E5", "F6"];
  vi.mocked(listDatasets).mockResolvedValue([
    {
      ...covid,
      report: {
        ...covid.report,
        population_counts: Object.fromEntries(names.map((name) => [name, 1])),
      },
    },
  ]);
  vi.mocked(api.getPopulationScores).mockResolvedValue({
    ...populationScores,
    items: names.map((name) => ({ ...populationScores.items[0], population: name })),
  });
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(
    overTime(names.map((name) => period("2026-12-01", name, { emotion_fear: 0.2 }))),
  );
  await openOverTime();
  const chart = await fearChart();

  for (const name of names) expect(lineColor(chart, name)).toMatch(/^#/);
  expect(lineColor(chart, "E5")).toBe(lineColor(chart, "A1"));
});

test("a missing score draws no bar, not a bar at 0", async () => {
  const [doctors, ...others] = populationScores.items;
  const withoutFear = Object.fromEntries(
    Object.entries(doctors.scores).filter(([key]) => key !== "emotion_fear"),
  );
  vi.mocked(api.getPopulationScores).mockResolvedValue({
    ...populationScores,
    items: [{ ...doctors, scores: withoutFear }, ...others],
  });
  await openOverall();

  expect(await barLabel("Fear: Doctors no value, Nurses 0.40, No population 0.10")).toBeTruthy();
});

const dateValue = (label: "From" | "To") => dateInput(label).value;

test("the dates start as the run's first and last post day, and ask for every period", async () => {
  await openOverTime();
  await fearChart();

  expect([dateValue("From"), dateValue("To")]).toEqual(["01 Jan 2025", "31 Jan 2027"]);
  expect(screen.getByText("Run data: 1 Jan 2025 – 31 Jan 2027 (UTC)")).toBeTruthy();
  expect(screen.getByRole("group", { name: "From" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Reset to all dates" })).toBeNull();
  expect(overTimeCalls().map(([, , query]) => query)).toEqual([
    { resolution: "month", weighting: "author" },
  ]);
});

test("a date that is the run's own first or last day is not sent", async () => {
  await openOverTime();
  await fearChart();

  setDate("To", "2026-12-31");
  await lastOverTimeQuery({ resolution: "month", to: "2026-12-31" });
  setDate("To", "2027-01-31");
  await lastOverTimeQuery({ resolution: "month" });
});

test.each(["2026-1-01", "01/12/2026", "2026-02-30", "next week"])(
  "%j is not a date, and the field says how to write one",
  async (text) => {
    await openOverTime();
    await fearChart();
    const calls = overTimeCalls().length;

    setDate("To", text);

    expect(screen.getByText("Enter a date as DD MMM YYYY, e.g. 01 Mar 2026.")).toBeTruthy();
    await afterDatesApply();
    expect(overTimeCalls()).toHaveLength(calls);
  },
);

test("Reset to all dates puts back the run's days after a change", async () => {
  await openOverTime();
  await fearChart();
  setDate("From", "2026-12-10");
  setDate("To", "2026-12-01");

  await userEvent.click(screen.getByRole("button", { name: "Reset to all dates" }));

  expect([dateValue("From"), dateValue("To")]).toEqual(["01 Jan 2025", "31 Jan 2027"]);
  expect(screen.queryByText("Choose a date on or after From.")).toBeNull();
  await lastOverTimeQuery({ resolution: "month" });
});

test.each(["Day", "Week", "Month", "Year"])("the dates apply by %s too", async (name) => {
  await openOverTime();
  await fearChart();
  await chooseResolution(name);

  setDate("From", "2026-03-04");

  await lastOverTimeQuery({ resolution: name.toLowerCase() as api.Resolution, from: "2026-03-04" });
});

test("a run without posts has no dates to choose", async () => {
  vi.mocked(api.getPopulationScores).mockResolvedValue({ ...populationScores, items: [] });
  vi.mocked(api.getPostDays).mockResolvedValue({ first_post_day: null, last_post_day: null });
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(overTime([]));
  await openOverTime();

  expect(await screen.findByText("No posts in this run")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Choose From" }).hasAttribute("disabled")).toBe(true);
  expect(screen.queryByText(/Run data:/)).toBeNull();
});

/** The files the page saves, with their names, as the browser would get them. */
function captureDownloads() {
  const saved: { name: string; blob: Blob }[] = [];
  const blobs = new Map<string, Blob>();
  URL.createObjectURL = vi.fn((blob: Blob) => {
    const url = `blob:${blobs.size}`;
    blobs.set(url, blob);
    return url;
  });
  URL.revokeObjectURL = vi.fn();
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    const blob = blobs.get(this.href);
    if (blob) saved.push({ name: this.download, blob });
  });
  onTestFinished(() => click.mockRestore());
  return saved;
}

async function downloadFigure(panel: HTMLElement, format: "PNG" | "SVG") {
  await userEvent.click(within(panel).getByRole("button", { name: "Download figure" }));
  const dialog = await screen.findByRole("dialog", { name: "Download figure" });
  if (format === "SVG") {
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Format" }));
    await userEvent.click(screen.getByRole("option", { name: "SVG, vector" }));
  }
  return dialog;
}

/** The SVG's text, line by line, and as one string with wrapped lines joined. */
async function svgText(blob: Blob) {
  const svg = new DOMParser().parseFromString(await blob.text(), "image/svg+xml");
  const lines = Array.from(svg.querySelectorAll("text"), (text) => text.textContent ?? "");
  return { lines, text: lines.join(" ") };
}

test("the Overall figure is the bars on screen, with the run's details, as an SVG", async () => {
  const saved = captureDownloads();
  await openOverall();
  await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10");

  const dialog = await downloadFigure(overallPanel(), "SVG");
  expect(within(dialog).queryByRole("group", { name: "Charts" })).toBeNull();
  await userEvent.click(within(dialog).getByRole("button", { name: "Download SVG" }));

  await waitFor(() => expect(saved).toHaveLength(1));
  expect(saved[0].name).toBe("job-13-emotions-overall-author-weighted.svg");
  const { text } = await svgText(saved[0].blob);
  expect(text).toMatch(/\(a\) Emotions/);
  expect(text).toContain("Doctors");
  expect(text).toMatch(/Each author counts once: a population's score is the mean/);
  expect(text).toContain("All posts, 1 Jan 2025 – 31 Jan 2027 (UTC).");
  // The version the scores were computed with, as the response says.
  expect(text).toContain(
    `Run #13 · covid_healthcare_workers · Emotions · Aggregation version ${populationScores.aggregation_version}.`,
  );
  expect(text).toMatch(/Research estimates, not a diagnosis/);
  expect(text).not.toMatch(/Each post counts once/);
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a population hidden in the Overall legend is left out of its figure, on the screen's axis", async () => {
  const saved = captureDownloads();
  await openOverall();
  await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10");
  await userEvent.click(within(overallPanel()).getByRole("checkbox", { name: "Nurses" }));
  // Without Nurses the screen's axis ends at 0.3.
  expect(within(overallPanel()).getByText("0.3")).toBeTruthy();

  const dialog = await downloadFigure(overallPanel(), "SVG");
  expect(within(dialog).getByText("The chart as it is on screen, in one file.")).toBeTruthy();
  await userEvent.click(within(dialog).getByRole("button", { name: "Download SVG" }));

  await waitFor(() => expect(saved).toHaveLength(1));
  const { lines } = await svgText(saved[0].blob);
  expect(lines).toContain("Doctors");
  expect(lines).toContain("No population");
  expect(lines).not.toContain("Nurses");
  expect(lines).toContain("0.3");
  expect(lines).not.toContain("0.4");
});

test("an Over time figure stacks the ticked charts, says each post counts once, and can leave out the details", async () => {
  const saved = captureDownloads();
  vi.mocked(api.getPopulationScores).mockResolvedValue(postWeighted);
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue({ ...monthly, weighting: "post" });
  renderPage(13, "?weighting=post");
  await userEvent.click(await screen.findByRole("tab", { name: "Over time" }));
  await fearChart();

  const dialog = await downloadFigure(overTimePanel(), "SVG");
  const charts = within(dialog).getByRole("group", { name: "Charts" });
  const boxes = within(charts).getAllByRole("checkbox") as HTMLInputElement[];
  expect(boxes.every((box) => box.checked)).toBe(true);
  await userEvent.click(within(charts).getByRole("checkbox", { name: "Fear" }));
  await userEvent.click(within(dialog).getByRole("checkbox", { name: /Include run details/ }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Download SVG" }));

  await waitFor(() => expect(saved).toHaveLength(1));
  expect(saved[0].name).toBe("job-13-emotions-over-time-by-month-post-weighted.svg");
  const { lines, text } = await svgText(saved[0].blob);
  const titles = lines.filter((line) => /^\([a-z]+\) /.test(line));
  expect(titles).toHaveLength(boxes.length - 1);
  expect(titles[0]).toMatch(/^\(a\) /);
  expect(titles.some((title) => title.endsWith(" Fear"))).toBe(false);
  expect(text).toMatch(/Each post counts once: a population's score is the mean/);
  // Without the details, the dates, periods and the note still show; the run does not.
  expect(text).toContain("Dates: 1 Jan 2025 – 31 Jan 2027. Monthly periods, UTC.");
  expect(text).not.toMatch(/weeks from Monday/);
  expect(text).toMatch(/Research estimates, not a diagnosis/);
  expect(text).not.toMatch(/Run #13|Aggregation version/);
});

test("a weekly figure says its weeks start on Monday", async () => {
  const saved = captureDownloads();
  vi.mocked(api.getPopulationScoresOverTime).mockResolvedValue(weekly);
  await openOverTime();
  await chooseResolution("Week");
  await fearChart();

  const dialog = await downloadFigure(overTimePanel(), "SVG");
  await userEvent.click(within(dialog).getByRole("button", { name: "Download SVG" }));

  await waitFor(() => expect(saved).toHaveLength(1));
  const { text } = await svgText(saved[0].blob);
  expect(text).toContain("Weekly periods, UTC, weeks from Monday.");
});

test("a PNG figure is saved at 300 DPI, and the button says it is preparing", async () => {
  const saved = captureDownloads();
  let finish: (blob: Blob) => void = () => {};
  vi.mocked(png.svgToPng).mockImplementationOnce(
    () => new Promise<Blob>((resolve) => (finish = resolve)),
  );
  await openOverall();
  await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10");

  const dialog = await downloadFigure(overallPanel(), "PNG");
  await userEvent.click(within(dialog).getByRole("button", { name: "Download PNG" }));

  const preparing = await within(dialog).findByRole("button", { name: "Preparing… (1 chart)" });
  expect((preparing as HTMLButtonElement).disabled).toBe(true);
  await act(async () => finish(new Blob(["png"], { type: "image/png" })));
  await waitFor(() => expect(saved).toHaveLength(1));
  expect(saved[0].name).toBe("job-13-emotions-overall-author-weighted.png");
  // 3.5 inches at 300 DPI.
  expect(vi.mocked(png.svgToPng).mock.calls[0][1].width).toBe(1050);
});

test("a figure too tall for one PNG says so, and saves nothing", async () => {
  const saved = captureDownloads();
  vi.mocked(png.fitsInCanvas).mockReturnValueOnce(false);
  await openOverall();
  await barLabel("Fear: Doctors 0.20, Nurses 0.40, No population 0.10");

  const dialog = await downloadFigure(overallPanel(), "PNG");
  await userEvent.click(within(dialog).getByRole("button", { name: "Download PNG" }));

  expect(
    await within(dialog).findByText(
      "This many charts is too tall for one PNG. Choose fewer charts, or download SVG.",
    ),
  ).toBeTruthy();
  expect(saved).toHaveLength(0);
  expect(png.svgToPng).not.toHaveBeenCalled();
});

test("with no chart ticked there is nothing to download", async () => {
  await openOverTime();
  await fearChart();

  const dialog = await downloadFigure(overTimePanel(), "PNG");
  for (const box of within(within(dialog).getByRole("group", { name: "Charts" })).getAllByRole(
    "checkbox",
  )) {
    await userEvent.click(box);
  }

  expect(
    (within(dialog).getByRole("button", { name: "Download PNG" }) as HTMLButtonElement).disabled,
  ).toBe(true);
});

async function chooseScores(name: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: "Scores" }));
  await userEvent.click(screen.getByRole("option", { name }));
}

/** The figure's drawn rectangles, without the background and the patterns' own tiles. */
const drawnRects = (root: Document) =>
  Array.from(root.querySelectorAll("rect"))
    .filter((rect) => !rect.closest("defs"))
    .slice(1);

test.each(["Emotions", "Ekman groups", "Sentiment"])(
  "the %s Overall figure draws the screen's bars, ticks, labels and population styles",
  async (scores) => {
    const saved = captureDownloads();
    await openOverall();
    await chooseScores(scores);
    const list = await within(overallPanel()).findByRole("list", {
      name: "Mean scores by population",
    });
    const categories = within(list)
      .getAllByRole("listitem")
      .map((bar) => bar.getAttribute("aria-label")?.split(":")[0] ?? "");
    const ticks = Array.from(
      // The axis is beside the plot, which holds the list in a box that can scroll.
      list.parentElement?.parentElement?.previousElementSibling?.children ?? [],
      (tick) => tick.textContent,
    );

    await downloadFigure(overallPanel(), "SVG");
    await userEvent.click(screen.getByRole("button", { name: "Download SVG" }));
    await waitFor(() => expect(saved).toHaveLength(1));

    const svg = await saved[0].blob.text();
    const root = new DOMParser().parseFromString(svg, "image/svg+xml");
    const { lines } = await svgText(saved[0].blob);
    expect(ticks).toHaveLength(3);
    for (const text of [...categories, ...ticks, "Doctors", "Nurses", "No population"]) {
      expect(lines).toContain(text);
    }
    // Three legend swatches, then a bar per population per category: every score has a value.
    const rects = drawnRects(root);
    expect(rects).toHaveLength(3 + categories.length * 3);
    const fills = new Set(rects.map((rect) => rect.getAttribute("fill")));
    expect(fills).toEqual(
      new Set([
        POPULATION_COLORS[0],
        `url(#pattern-stripes-${POPULATION_COLORS[1].slice(1)})`,
        `url(#pattern-horizontal-${tokens.color.unassignedPopulation.slice(1)})`,
      ]),
    );
  },
);

test.each(["Emotions", "Ekman groups", "Sentiment"])(
  "the %s Over time figure draws the screen's charts with each population's dash",
  async (scores) => {
    const saved = captureDownloads();
    await openOverTime();
    await fearChart();
    await chooseScores(scores);
    const titles = within(overTimePanel())
      .getAllByRole("heading", { level: 3 })
      .map((heading) => heading.textContent);

    await downloadFigure(overTimePanel(), "SVG");
    await userEvent.click(screen.getByRole("button", { name: "Download SVG" }));
    await waitFor(() => expect(saved).toHaveLength(1));

    const svg = await saved[0].blob.text();
    const root = new DOMParser().parseFromString(svg, "image/svg+xml");
    const { lines } = await svgText(saved[0].blob);
    const figureTitles = lines
      .filter((line) => /^\([a-z]+\) /.test(line))
      .map((line) => line.replace(/^\([a-z]+\) /, ""));
    expect(figureTitles).toEqual(titles);
    // On screen and in the figure, Doctors' line is solid, Nurses' dashed, No population's long.
    const screenDashes = Array.from(
      overTimePanel().querySelectorAll('[data-series] path[stroke-dasharray="6 4"]'),
    );
    expect(screenDashes.length).toBeGreaterThan(0);
    const dashes = new Set(
      Array.from(root.querySelectorAll("[stroke-dasharray]"), (path) =>
        path.getAttribute("stroke"),
      ),
    );
    expect(dashes).toEqual(new Set([POPULATION_COLORS[1], tokens.color.unassignedPopulation]));
  },
);
