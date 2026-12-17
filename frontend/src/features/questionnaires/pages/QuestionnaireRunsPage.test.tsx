import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { expect, test } from "vitest";

import { fakeApi } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { QuestionnaireRun } from "../api";
import { choicesRoutes, runsRoute } from "../testData";
import { QuestionnaireRunsPage } from "./QuestionnaireRunsPage";

const succeeded: QuestionnaireRun = {
  id: 12,
  project_id: 1,
  type: "questionnaire",
  params: {
    questionnaire_id: "big_five_demo",
    dataset_id: 2,
    provider: "ollama",
    model: "llama3.1:8b",
    posts_per_author: 20,
  },
  status: "succeeded",
  progress: { done: 4120, total: null },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-11-29T10:00:00Z",
  queued_at: "2026-11-29T10:00:00Z",
  started_at: "2026-11-29T15:00:00Z",
  finished_at: "2026-11-29T18:00:00Z",
};

function OpenedRun() {
  return <h1>Run {useParams().runId}</h1>;
}

function renderPage(runs: QuestionnaireRun[]) {
  fakeApi({ ...choicesRoutes, ...runsRoute(runs) });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires"]}>
          <Routes>
            <Route path="projects/:projectId/questionnaires" element={<QuestionnaireRunsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<OpenedRun />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const rowOf = async (name: string) =>
  (await screen.findByRole("gridcell", { name })).closest("[role=row]") as HTMLElement;

test("lists each run with the names of its questionnaire, dataset and LLM", async () => {
  renderPage([succeeded]);

  const row = await rowOf("Big Five");
  expect(within(row).getByText("covid_healthcare_workers")).toBeTruthy();
  expect(within(row).getByText("4,120")).toBeTruthy();
  expect(within(row).getByText("Llama 3.1 8B (local)")).toBeTruthy();
  expect(within(row).getByText("Done")).toBeTruthy();
  expect(within(row).getByText("29 Nov 2026")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Run questionnaire" }).getAttribute("href")).toBe(
    "/projects/1/questionnaires/new",
  );
});

test("a run whose dataset and model are gone still shows what it ran on", async () => {
  renderPage([{ ...succeeded, params: { ...succeeded.params, dataset_id: 9, model: "old:1b" } }]);

  const row = await rowOf("Big Five");
  expect(within(row).getByText("Dataset #9")).toBeTruthy();
  expect(within(row).getByText("old:1b")).toBeTruthy();
});

test("clicking a run opens its page", async () => {
  renderPage([succeeded]);

  await userEvent.click(await screen.findByRole("gridcell", { name: "Big Five" }));

  expect(await screen.findByRole("heading", { name: "Run 12" })).toBeTruthy();
});

test("a project with no questionnaire runs says so", async () => {
  renderPage([]);

  expect(await screen.findByText("No questionnaire runs yet")).toBeTruthy();
});
