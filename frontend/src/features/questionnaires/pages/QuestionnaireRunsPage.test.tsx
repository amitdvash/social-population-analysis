import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { QuestionnaireRun } from "../api";
import { choicesRoutes, groqModel, lockedModel, runsRoute, succeeded } from "../testData";
import { QuestionnaireRunsPage } from "./QuestionnaireRunsPage";

function Opened({ page }: { page: string }) {
  return <h1>{`${page} ${useParams().runId}`}</h1>;
}

function renderPage(runs: QuestionnaireRun[], routes: FakeRoutes = {}) {
  fakeApi({ ...choicesRoutes, ...runsRoute(runs), ...routes });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires"]}>
          <Routes>
            <Route path="projects/:projectId/questionnaires" element={<QuestionnaireRunsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<Opened page="Run" />} />
            <Route
              path="projects/:projectId/questionnaires/:runId"
              element={<Opened page="Results of run" />}
            />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const rowOf = async (name: string) =>
  (await screen.findByRole("gridcell", { name })).closest("[role=row]") as HTMLElement;

test("a run on another user's added model shows the name it was started with", async () => {
  const params = {
    ...succeeded.params,
    provider: "groq",
    model: "maker/quartz",
    model_label: "Maker: Quartz",
  };
  renderPage([{ ...succeeded, params }], {
    "GET /api/questionnaires/models": { status: 200, body: [groqModel] },
  });

  expect(await screen.findByText("Maker: Quartz on Groq")).toBeTruthy();
});

test("lists each run with the names of its questionnaire, dataset and LLM", async () => {
  renderPage([succeeded]);

  const row = await rowOf("Big Five");
  expect(within(row).getByText("covid_healthcare_workers")).toBeTruthy();
  expect(within(row).getByText("4,120")).toBeTruthy();
  expect(within(row).getByText("Llama 3.1 8B (local) on Ollama")).toBeTruthy();
  expect(within(row).getByText("Done")).toBeTruthy();
  expect(within(row).getByText("29 Nov 2026")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Run questionnaire" }).getAttribute("href")).toBe(
    "/projects/1/questionnaires/new",
  );
});

test("a run of a sample shows how many authors it chose, not how many the dataset has", async () => {
  const populations = [
    { population: "Doctors", authors: 5 },
    { population: "Nurses", authors: null },
  ];
  renderPage([{ ...succeeded, params: { ...succeeded.params, populations } }]);

  expect(within(await rowOf("Big Five")).getByText("1,815")).toBeTruthy();
});

test("one model at two providers shows as two", async () => {
  const runs = [groqModel, lockedModel].map(({ provider, model }, index) => ({
    ...succeeded,
    id: index + 1,
    params: { ...succeeded.params, provider, model },
  }));
  renderPage(runs, {
    "GET /api/questionnaires/models": { status: 200, body: [groqModel, lockedModel] },
  });

  expect(await screen.findByText("GPT-OSS 120B on Groq")).toBeTruthy();
  expect(screen.getByText("GPT-OSS 120B on OpenRouter")).toBeTruthy();
});

test("a run whose dataset and model are gone still shows what it ran on", async () => {
  renderPage([{ ...succeeded, params: { ...succeeded.params, dataset_id: 9, model: "old:1b" } }]);

  const row = await rowOf("Big Five");
  expect(within(row).getByText("Dataset #9")).toBeTruthy();
  expect(within(row).getByText("old:1b on Ollama")).toBeTruthy();
});

test.each([
  ["succeeded", "Results of run 12"],
  ["running", "Run 12"],
  ["failed", "Run 12"],
] as const)("clicking a %s run opens %s", async (status, heading) => {
  renderPage([{ ...succeeded, status }]);

  await userEvent.click(await screen.findByRole("gridcell", { name: "Big Five" }));

  expect(await screen.findByRole("heading", { name: heading })).toBeTruthy();
});

test("a project with no questionnaire runs says so", async () => {
  renderPage([]);

  expect(await screen.findByText("No questionnaire runs yet")).toBeTruthy();
});
