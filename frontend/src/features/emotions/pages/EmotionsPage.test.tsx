import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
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
    population_counts: null,
    authors_without_population: null,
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

test("an interrupted run says so when it has no error", async () => {
  vi.mocked(api.listEmotionRuns).mockResolvedValue([aRun(14, 2, { status: "interrupted" })]);
  renderPage();

  expect(await screen.findByText(/It was interrupted/)).toBeTruthy();
});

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
