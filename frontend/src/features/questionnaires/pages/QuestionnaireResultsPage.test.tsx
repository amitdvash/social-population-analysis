import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test } from "vitest";

import { fakeApi } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { mockElementWidths } from "../../../shared/mockElementWidths";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { QuestionnaireRun, RunSummary } from "../api";
import { choicesRoutes, succeeded } from "../testData";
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
      ...answers,
    },
  }));

const doctors: Population = {
  name: "Doctors",
  authors_total: 4,
  authors_by_outcome: { scored: 4, not_enough_data: 0, invalid_response: 0, posts_too_long: 0 },
  traits: [
    { name: "extraversion", authors: 4, mean: 2.5, std: 0.5 },
    { name: "openness", authors: 4, mean: 4, std: 1 },
  ],
  items: itemsWith({ "1": 1, "5": 2, insufficient_evidence: 1 }),
};

const withoutPopulation: Population = {
  name: null,
  authors_total: 2,
  authors_by_outcome: { scored: 0, not_enough_data: 2, invalid_response: 0, posts_too_long: 0 },
  traits: [
    { name: "extraversion", authors: 0, mean: null, std: null },
    { name: "openness", authors: 0, mean: null, std: null },
  ],
  items: itemsWith({ not_enough_data: 2 }),
};

const summary: RunSummary = {
  job_id: 12,
  params: succeeded.params,
  provenance: { prompt_version: "author_v3", questionnaire_version: 1, model_revision: "46e0c1" },
  authors_total: 6,
  authors_by_outcome: { scored: 4, not_enough_data: 2, invalid_response: 0, posts_too_long: 0 },
  traits: doctors.traits,
  populations: [doctors, withoutPopulation],
  items: itemsWith({ "1": 1, "5": 2, insufficient_evidence: 1, not_enough_data: 2 }),
};

beforeEach(() => {
  mockElementWidths(() => 0);
});

function renderPage(results: RunSummary = summary, run: QuestionnaireRun = succeeded) {
  const requests = fakeApi({
    ...choicesRoutes,
    "GET /api/projects/1/jobs/12": { status: 200, body: run },
    "GET /api/projects/1/questionnaire-runs/12/summary": { status: 200, body: results },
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

test("compares the populations' scores per trait", async () => {
  renderPage();

  expect(
    await screen.findByRole("heading", { level: 1, name: "Big Five · covid_healthcare_workers" }),
  ).toBeTruthy();
  expect(screen.getByText("Run #12 · Llama 3.1 8B (local) · finished 29 Nov 2026")).toBeTruthy();
  expect(screen.getByText(/never a diagnosis/)).toBeTruthy();
  expect(screen.getByText("of 6 · 2 with too little text")).toBeTruthy();
  expect(
    screen.getByRole("listitem", { name: "Extraversion: Doctors 2.5, No population no value" }),
  ).toBeTruthy();
});

test("shows the share of each answer among the scored authors", async () => {
  renderPage();

  expect(
    await screen.findAllByRole("img", {
      name: "Doctors: Very inaccurate 25% (1), Very accurate 50% (2), Not enough evidence 25% (1)",
    }),
  ).toHaveLength(2);
  expect(screen.getAllByText("No scored authors")).toHaveLength(2);
});

test("a dataset without populations shows one group", async () => {
  renderPage({ ...summary, populations: [] });

  expect(await screen.findByRole("listitem", { name: "Extraversion: 2.5" })).toBeTruthy();
  expect(screen.queryByText("No population")).toBeNull();
  expect(screen.getAllByText(/^of /)).toHaveLength(1);
});

test("Run details shows what the scores depend on", async () => {
  renderPage();

  await userEvent.click(await screen.findByRole("tab", { name: "Run details" }));

  expect(screen.getByText("Big Five · version 1")).toBeTruthy();
  expect(screen.getByText("46e0c1")).toBeTruthy();
  expect(screen.getByText("author_v3")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Open the run's page" }).getAttribute("href")).toBe(
    "/projects/1/runs/12",
  );
});

test.each(["running", "failed"] as const)("a %s run leads to its progress page", async (status) => {
  const requests = renderPage(summary, { ...succeeded, status });

  expect(await screen.findByRole("heading", { name: "Run progress" })).toBeTruthy();
  expect(requests.some(({ url }) => url.endsWith("/summary"))).toBe(false);
});
