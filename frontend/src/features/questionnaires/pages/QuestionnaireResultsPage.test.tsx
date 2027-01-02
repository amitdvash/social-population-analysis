import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test } from "vitest";

import { fakeApi } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { mockElementWidths } from "../../../shared/mockElementWidths";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { AuthorScoresPage, QuestionnaireRun, RunSummary } from "../api";
import { bigFive, choicesRoutes, succeeded } from "../testData";
import { QuestionnaireResultsPage } from "./QuestionnaireResultsPage";

type Population = RunSummary["populations"][number];

const itemsWith = (answers: Record<string, number>) =>
  [
    { item_id: "e1", text: "I am talkative." },
    { item_id: "o1", text: "I like new ideas." },
  ].map((item) => ({
    ...item,
    counts: {
      "1": 0,
      "3": 0,
      "5": 0,
      insufficient_evidence: 0,
      not_enough_data: 0,
      invalid_response: 0,
      posts_too_long: 0,
      timed_out: 0,
      posts_refused: 0,
      ...answers,
    },
  }));

const doctors: Population = {
  name: "Doctors",
  authors_total: 4,
  authors_by_outcome: {
    scored: 4,
    insufficient_evidence: 0,
    not_enough_data: 0,
    invalid_response: 0,
    posts_too_long: 0,
    timed_out: 0,
    posts_refused: 0,
  },
  traits: [
    { name: "extraversion", authors: 4, mean: 2.5, std: 0.5 },
    { name: "openness", authors: 4, mean: 4, std: 1 },
  ],
  items: itemsWith({ "1": 1, "5": 2, insufficient_evidence: 1 }),
};

const withoutPopulation: Population = {
  name: null,
  authors_total: 2,
  authors_by_outcome: {
    scored: 0,
    insufficient_evidence: 0,
    not_enough_data: 2,
    invalid_response: 0,
    posts_too_long: 0,
    timed_out: 0,
    posts_refused: 0,
  },
  traits: [
    { name: "extraversion", authors: 0, mean: null, std: null },
    { name: "openness", authors: 0, mean: null, std: null },
  ],
  items: itemsWith({ not_enough_data: 2 }),
};

const summary: RunSummary = {
  job_id: 12,
  params: succeeded.params,
  questionnaire: bigFive,
  provenance: { prompt_version: "author_v3", questionnaire_version: 1, model_revision: "46e0c1" },
  providers: [],
  models_reported: [],
  authors_total: 6,
  authors_by_outcome: {
    scored: 4,
    insufficient_evidence: 0,
    not_enough_data: 2,
    invalid_response: 0,
    posts_too_long: 0,
    timed_out: 0,
    posts_refused: 0,
  },
  traits: doctors.traits,
  populations: [doctors, withoutPopulation],
  items: itemsWith({ "1": 1, "5": 2, insufficient_evidence: 1, not_enough_data: 2 }),
};

type Author = AuthorScoresPage["items"][number];

const scoredDoctor: Author = {
  author_id: "a1",
  population: "Doctors",
  outcome: "scored",
  scores: { extraversion: 2.5, openness: null },
};
const unscoredNurse: Author = {
  author_id: "a2",
  population: "Nurses",
  outcome: "not_enough_data",
  scores: { extraversion: null, openness: null },
};
const withNoPopulation: Author = {
  author_id: "a30",
  population: null,
  outcome: "scored",
  scores: { extraversion: 4, openness: 3 },
};

/** 30 authors: the second page holds the one without a population. */
const authorsPage = (request: Request) => {
  const page = Number(new URL(request.url).searchParams.get("page"));
  const items = page === 1 ? [scoredDoctor, unscoredNurse] : [withNoPopulation];
  return { status: 200, body: { items, total: 30, page, page_size: 25 } };
};

beforeEach(() => {
  mockElementWidths(() => 0);
});

function renderPage(results: RunSummary = summary, run: QuestionnaireRun = succeeded) {
  const requests = fakeApi({
    ...choicesRoutes,
    "GET /api/projects/1/jobs/12": { status: 200, body: run },
    "GET /api/projects/1/questionnaire-runs/12/summary": { status: 200, body: results },
    "GET /api/projects/1/questionnaire-runs/12/authors": authorsPage,
  });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires/12"]}>
          <Routes>
            <Route
              path="projects/:projectId/questionnaires/:runId"
              element={<QuestionnaireResultsPage />}
            />
            <Route path="projects/:projectId/runs/:runId" element={<h1>Run progress</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  return requests;
}

test("says which providers and model answered", async () => {
  const run = {
    ...succeeded,
    params: { ...succeeded.params, provider: "groq", model: "openai/gpt-oss-20b" },
  };
  renderPage(
    {
      ...summary,
      providers: ["Groq", "OpenRouter"],
      models_reported: ["openai/gpt-oss-20b-2508"],
    },
    run,
  );

  expect(
    await screen.findByText(
      /openai\/gpt-oss-20b on Groq and OpenRouter · answered by openai\/gpt-oss-20b-2508 · /,
    ),
  ).toBeTruthy();
});

test("a run from before the reported model was saved names only the chosen one", async () => {
  renderPage();

  expect(await screen.findByText(/Llama 3\.1 8B \(local\) on Ollama · /)).toBeTruthy();
  expect(screen.queryByText(/answered by/)).toBeNull();
});

test("says the run's reasoning and text, and that other settings are not comparable", async () => {
  const params: QuestionnaireRun["params"] = {
    ...succeeded.params,
    reasoning: "high",
    text_per_author: "long",
  };
  const provenance = { ...summary.provenance, max_posts_bytes: 48000 };
  renderPage({ ...summary, provenance }, { ...succeeded, params });

  expect(
    await screen.findByText(
      "Reasoning: High. Text per author: Long, up to about 48,000 English or 24,000 Hebrew characters. Runs with different settings are not directly comparable.",
    ),
  ).toBeTruthy();
});

test("a run from before the settings could be chosen says what it used", async () => {
  renderPage({ ...summary, provenance: { ...summary.provenance, max_posts_bytes: 12000 } });

  expect(
    await screen.findByText(
      /^Reasoning: the model's default, or Low where the model takes it\. Text per author: Standard, up to about 12,000 English/,
    ),
  ).toBeTruthy();
});

test("compares the populations' scores per trait", async () => {
  renderPage();

  expect(
    await screen.findByRole("heading", { level: 1, name: "Big Five · covid_healthcare_workers" }),
  ).toBeTruthy();
  expect(
    screen.getByText(
      "Run #12 · Llama 3.1 8B (local) on Ollama · All authors · finished 29 Nov 2026",
    ),
  ).toBeTruthy();
  expect(screen.getByText(/never a diagnosis/)).toBeTruthy();
  expect(screen.getByText("of 6 · 2 with too little text")).toBeTruthy();
  expect(
    screen.getByRole("listitem", { name: "Extraversion: Doctors 2.5, No population no value" }),
  ).toBeTruthy();
});

test("shows the share of each answer among the authors with a valid reply", async () => {
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "Per item" }));

  expect(
    await screen.findAllByRole("img", {
      name: "Doctors: Very inaccurate 25% (1), Very accurate 50% (2), Not enough evidence 25% (1)",
    }),
  ).toHaveLength(2);
  expect(screen.getAllByText("No valid replies")).toHaveLength(2);
});

test("says how many authors had not enough evidence for any item", async () => {
  const outcomes = { ...summary.authors_by_outcome, insufficient_evidence: 1, not_enough_data: 1 };
  renderPage({ ...summary, authors_by_outcome: outcomes });

  expect(
    await screen.findByText("of 6 · 1 with not enough evidence · 1 with too little text"),
  ).toBeTruthy();
});

test.each([
  [100, "of 6 · 2 with fewer than 100 words"],
  [1, "of 6 · 2 with fewer than 1 word"],
])("says the minimum of %i words the run required", async (min_words, caption) => {
  renderPage({ ...summary, provenance: { ...summary.provenance, min_words } });

  expect(await screen.findByText(caption)).toBeTruthy();
});

test("says how many authors' posts the provider refused", async () => {
  const outcomes = { ...summary.authors_by_outcome, posts_refused: 2, not_enough_data: 0 };
  renderPage({ ...summary, authors_by_outcome: outcomes });

  expect(await screen.findByText("of 6 · 2 whose posts the provider refused")).toBeTruthy();
});

test("shows the questionnaire as it was in the run, not as it is now", async () => {
  renderPage({ ...summary, questionnaire: { ...bigFive, title: "Older title", version: 7 } });

  expect(
    await screen.findByRole("heading", { name: "Older title · covid_healthcare_workers" }),
  ).toBeTruthy();
});

test("a dataset without populations shows one group", async () => {
  renderPage({ ...summary, populations: [] });

  expect(await screen.findByRole("listitem", { name: "Extraversion: 2.5" })).toBeTruthy();
  expect(screen.queryByText("No population")).toBeNull();
  expect(screen.getAllByText(/^of /)).toHaveLength(1);
});

/** The table of authors, below the one of the populations' scores. */
const authorsTable = () =>
  screen.getByRole("row", { name: /^a1/ }).closest("[role=grid]") as HTMLElement;

const cellsOf = (row: HTMLElement) =>
  within(row)
    .getAllByRole("gridcell")
    .map((cell) => cell.textContent);

test("Authors shows each author's population and scores, a page at a time", async () => {
  mockElementWidths(() => 1200);
  renderPage();
  await screen.findByRole("link", { name: "Download authors as CSV" });

  expect(cellsOf(await screen.findByRole("row", { name: /^a1/ }))).toEqual([
    "a1",
    "Doctors",
    "Scored",
    "2.50",
    "—",
  ]);
  expect(cellsOf(screen.getByRole("row", { name: /^a2/ }))).toEqual([
    "a2",
    "Nurses",
    "Too little text",
    "—",
    "—",
  ]);

  // The populations' table above has its own pages.
  const [, nextAuthors] = screen.getAllByRole("button", { name: /next page/i });
  await userEvent.click(nextAuthors);

  expect(cellsOf(await screen.findByRole("row", { name: /^a30/ }))).toEqual([
    "a30",
    "No population",
    "Scored",
    "4.00",
    "3.00",
  ]);
});

test("Authors of a dataset without populations has no population column", async () => {
  mockElementWidths(() => 1200);
  renderPage({ ...summary, populations: [] });
  await screen.findByRole("link", { name: "Download authors as CSV" });

  expect(cellsOf(await screen.findByRole("row", { name: /^a1/ }))).toEqual([
    "a1",
    "Scored",
    "2.50",
    "—",
  ]);
  expect(within(authorsTable()).queryByRole("columnheader", { name: "Population" })).toBeNull();
});

test("the authors download as CSV and Excel", async () => {
  renderPage();
  await screen.findByRole("link", { name: "Download authors as CSV" });

  const url = `${window.location.origin}/api/projects/1/questionnaire-runs/12/scores`;
  const href = (name: string) => screen.getByRole("link", { name }).getAttribute("href");
  expect(href("Download authors as CSV")).toBe(`${url}?format=csv`);
  expect(href("Download authors as Excel")).toBe(`${url}?format=xlsx`);
});

test("authors too many for an Excel file download as CSV only", async () => {
  // Five columns: 400,000 authors are exactly the 2,000,000 cells a file can hold.
  renderPage({ ...summary, authors_total: 400_001 });
  await screen.findByRole("link", { name: "Download authors as CSV" });

  expect(screen.getByRole("link", { name: "Download authors as CSV" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Download authors as Excel" })).toBeNull();
  expect(screen.getByText(/Too large for an Excel file/)).toBeTruthy();
});

test("the header says which authors a run chose, and there is no Run details tab", async () => {
  const populations = [
    { population: "Doctors", authors: 20 },
    { population: null, authors: null },
  ];
  renderPage(summary, { ...succeeded, params: { ...succeeded.params, populations } });

  expect(
    await screen.findByText(
      "Run #12 · Llama 3.1 8B (local) on Ollama · Doctors: a random sample of 20 · No population: all · finished 29 Nov 2026",
    ),
  ).toBeTruthy();
  expect(screen.queryByRole("tab", { name: "Run details" })).toBeNull();
  expect(screen.getByRole("link", { name: "View run" }).getAttribute("href")).toBe(
    "/projects/1/runs/12",
  );
});

test("the header says which dates and languages a run read", async () => {
  const post_filters: QuestionnaireRun["params"]["post_filters"] = [
    { kind: "date_range", first_day: "2021-01-01", last_day: "2021-12-31" },
    { kind: "languages", languages: ["he"] },
  ];
  renderPage(summary, { ...succeeded, params: { ...succeeded.params, post_filters } });

  expect(
    await screen.findByText(
      /All authors · Posts from 1 Jan 2021 to 31 Dec 2021 · Languages: he · finished/,
    ),
  ).toBeTruthy();
});

test("the Overall tab has no Answers per item preview", async () => {
  renderPage();

  expect(await screen.findByRole("heading", { name: "Scores by population" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Answers per item" })).toBeNull();
});

test.each(["running", "failed"] as const)("a %s run leads to its progress page", async (status) => {
  const requests = renderPage(summary, { ...succeeded, status });

  expect(await screen.findByRole("heading", { name: "Run progress" })).toBeTruthy();
  expect(requests.some(({ url }) => url.endsWith("/summary"))).toBe(false);
});

test("a run whose dataset was deleted explains why it has no results", async () => {
  const message = "Dataset not found.";
  fakeApi({
    ...choicesRoutes,
    "GET /api/projects/1/jobs/12": { status: 200, body: succeeded },
    "GET /api/projects/1/questionnaire-runs/12/summary": {
      status: 404,
      body: { code: "dataset_not_found", message, details: null },
    },
  });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires/12"]}>
          <Routes>
            <Route
              path="projects/:projectId/questionnaires/:runId"
              element={<QuestionnaireResultsPage />}
            />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );

  expect(await screen.findByText(message)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /try again|retry/i })).toBeNull();
});
