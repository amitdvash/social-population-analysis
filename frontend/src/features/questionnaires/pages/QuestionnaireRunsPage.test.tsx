import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { ListedQuestionnaireRun } from "../api";
import { choicesRoutes, groqModel, lockedModel, runsRoute, succeeded } from "../testData";
import { QuestionnaireRunsPage } from "./QuestionnaireRunsPage";

function Opened({ page }: { page: string }) {
  return <h1>{`${page} ${useParams().runId}`}</h1>;
}

function renderPage(runs: ListedQuestionnaireRun[], routes: FakeRoutes = {}) {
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

test("lists each run with its questionnaire, dataset, LLM, scope and progress", async () => {
  renderPage([{ ...succeeded, selection: { authors: 4100, posts: 88000, populations: [] } }]);

  const row = await rowOf("#12");
  expect(await within(row).findByText("covid_healthcare_workers")).toBeTruthy();
  expect(within(row).getByText("Big Five")).toBeTruthy();
  expect(within(row).getByText("Llama 3.1 8B (local) on Ollama")).toBeTruthy();
  expect(within(row).getByText("All authors · up to 20 posts per author")).toBeTruthy();
  expect(within(row).getByText("4,100")).toBeTruthy();
  expect(within(row).getByText("≤ 82,000")).toBeTruthy();
  expect(within(row).getByText("Done")).toBeTruthy();
  expect(within(row).getByRole("progressbar", { name: "Run #12 progress" })).toBeTruthy();
  expect(within(row).getByText("29 Nov 2026")).toBeTruthy();
});

test("runs keep the names they started with when the choices don't load", async () => {
  renderPage([succeeded], {
    "GET /api/questionnaires": { status: 500, body: { code: "http_error", message: "Down." } },
  });

  expect(await screen.findByText(/The questionnaires and datasets didn't load/)).toBeTruthy();
  expect(screen.getByText("Big Five · covid_tweets")).toBeTruthy();
});

test("lists only questionnaire runs", async () => {
  renderPage([succeeded, { ...succeeded, id: 13, type: "emotions" }]);

  await rowOf("#12");
  expect(screen.queryByRole("gridcell", { name: "#13" })).toBeNull();
});

test("an active run can be stopped or cancelled from the list, and a stopped one resumed", async () => {
  renderPage([
    { ...succeeded, id: 1, status: "running" },
    { ...succeeded, id: 2, status: "stopped" },
  ]);

  const running = within(await rowOf("#1"));
  expect(running.getByRole("button", { name: "Stop" })).toBeTruthy();
  expect(running.getByRole("button", { name: "Cancel" })).toBeTruthy();
  expect(within(await rowOf("#2")).getByRole("button", { name: "Resume" })).toBeTruthy();
});

test("a search finds runs by questionnaire", async () => {
  renderPage([succeeded]);
  await screen.findByText("covid_healthcare_workers");

  await userEvent.type(screen.getByLabelText("Find a run"), "big five");
  expect(screen.getByRole("gridcell", { name: "#12" })).toBeTruthy();
  await userEvent.type(screen.getByLabelText("Find a run"), " x");

  expect(screen.getByText('No run matches "big five x"')).toBeTruthy();
});

test("a run of a sample shows how many authors it chose, not how many the dataset has", async () => {
  const populations = [
    { population: "Doctors", authors: 5 },
    { population: "Nurses", authors: null },
  ];
  renderPage([{ ...succeeded, params: { ...succeeded.params, populations } }]);

  expect(await within(await rowOf("#12")).findByText("1,815")).toBeTruthy();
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

  const row = await rowOf("#12");
  expect(await within(row).findByText("Dataset #9")).toBeTruthy();
  expect(within(row).getByText("Big Five")).toBeTruthy();
  expect(within(row).getByText("old:1b on Ollama")).toBeTruthy();
});

test.each([
  ["succeeded", "Results of run 12"],
  ["running", "Run 12"],
  ["failed", "Run 12"],
] as const)("clicking a %s run opens %s", async (status, heading) => {
  renderPage([{ ...succeeded, status }]);

  await userEvent.click(await screen.findByRole("gridcell", { name: "#12" }));

  expect(await screen.findByRole("heading", { name: heading })).toBeTruthy();
});

test("a project with no questionnaire runs says so", async () => {
  renderPage([]);

  expect(await screen.findByText("No questionnaire runs yet")).toBeTruthy();
});

test("a project with no datasets says to upload one first", async () => {
  renderPage([], {
    "GET /api/projects/1/datasets": {
      status: 200,
      body: { items: [], total: 0, page: 1, page_size: 100 },
    },
  });

  expect(await screen.findByText("No datasets yet")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Upload dataset" }).getAttribute("href")).toBe(
    "/projects/1/datasets/upload",
  );
});

test("a run can't start while the feature is not ready, and the page says why", async () => {
  renderPage([succeeded], {
    "GET /api/features": {
      status: 200,
      body: [{ key: "questionnaires", ready: false, reason: "The setup failed." }],
    },
  });

  expect(await screen.findByText("New runs can't start yet. The setup failed.")).toBeTruthy();
  const button = screen.getByRole("button", { name: "Run questionnaire" }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
});
