import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { expect, test } from "vitest";

import { fakeApi } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { QuestionnaireRun } from "../api";
import { choicesRoutes, runsRoute, succeeded } from "../testData";
import { QuestionnaireRunsPage } from "./QuestionnaireRunsPage";

function Opened({ page }: { page: string }) {
  return <h1>{`${page} ${useParams().runId}`}</h1>;
}

function renderPage(runs: QuestionnaireRun[]) {
  fakeApi({ ...choicesRoutes, ...runsRoute(runs) });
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
