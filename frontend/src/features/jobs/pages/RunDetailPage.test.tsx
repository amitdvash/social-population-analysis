import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { getRun, type RunDetails } from "../api";
import { RunDetailPage } from "./RunDetailPage";

vi.mock("../api");

const run: RunDetails = {
  id: 14,
  name: "PHQ-9 questionnaire",
  dataset_name: "covid_healthcare_workers",
  status: "running",
  percent: 30,
  progress_text: "1,240 / 4,120 authors",
  started_by: "Noa Tal",
  started_at: "2026-12-01T10:00:00Z",
  authors_done: 1240,
  authors_total: 4120,
  batches_done: 12,
  batches_total: 42,
  batch_size: 100,
  running_minutes: 108,
  minutes_left: 240,
  llm_cost: "Free",
  llm_cost_note: "OpenRouter free model",
  parameters: [{ label: "Prompt version", value: "v3" }],
  log: [{ time: "09:12", event: "Run queued" }],
};

function renderPage(details: RunDetails) {
  vi.mocked(getRun).mockResolvedValue(details);
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/runs/14"]}>
          <Routes>
            <Route path="projects/:projectId/runs/:runId" element={<RunDetailPage />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

test("shows the run's progress, parameters and log, with a way back to Runs", async () => {
  renderPage(run);

  expect(
    await screen.findByRole("heading", { level: 1, name: "PHQ-9 questionnaire · run #14" }),
  ).toBeTruthy();
  expect(getRun).toHaveBeenCalledWith(1, 14);
  expect(screen.getByText("covid_healthcare_workers · started 1 Dec 2026 by Noa Tal")).toBeTruthy();
  expect(screen.getByText("1 h 48 min")).toBeTruthy();
  expect(screen.getByText("Batch 13 is running")).toBeTruthy();
  expect(screen.getByRole("progressbar", { name: "Authors scored" })).toBeTruthy();
  expect(screen.getByRole("definition").textContent).toBe("v3");
  expect(screen.getByRole("gridcell", { name: "Run queued" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Runs" }).getAttribute("href")).toBe("/projects/1/runs");
  expect(screen.getByRole("button", { name: "Cancel run" })).toBeTruthy();
});

test("a finished run can't be cancelled", async () => {
  renderPage({ ...run, status: "done", percent: 100 });

  await screen.findByRole("heading", { level: 1 });
  expect(screen.queryByRole("button", { name: "Cancel run" })).toBeNull();
});
