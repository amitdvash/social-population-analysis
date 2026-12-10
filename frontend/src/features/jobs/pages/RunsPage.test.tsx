import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { cancelRun, listRuns, resumeRun, type Run } from "../api";
import { RunsPage } from "./RunsPage";

vi.mock("../api");

const running: Run = {
  id: 14,
  name: "PHQ-9 questionnaire",
  dataset_name: "covid_healthcare_workers",
  status: "running",
  percent: 30,
  progress_text: "1,240 / 4,120 authors",
  started_by: "Noa Tal",
  started_at: "2026-12-05T09:12:00Z",
};
const failed: Run = {
  ...running,
  id: 12,
  name: "GAD-7 questionnaire",
  status: "failed",
  percent: 33,
  progress_text: "Stopped at batch 34 of 103",
};
const done: Run = { ...running, id: 9, name: "Topic modeling", status: "done", percent: 100 };

function OpenedRun() {
  return <h1>Run {useParams().runId}</h1>;
}

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/runs"]}>
          <Routes>
            <Route path="projects/:projectId/runs" element={<RunsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<OpenedRun />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const rowOf = async (name: string) =>
  (await screen.findByRole("gridcell", { name })).closest("[role=row]") as HTMLElement;

beforeEach(() => {
  vi.mocked(listRuns).mockReset().mockResolvedValue([running, failed, done]);
  vi.mocked(cancelRun).mockReset();
  vi.mocked(resumeRun).mockReset();
});

test("shows each run's status and progress, with the action its status allows", async () => {
  renderPage();

  const runningRow = await rowOf("PHQ-9 questionnaire");
  expect(within(runningRow).getByText("Running")).toBeTruthy();
  expect(within(runningRow).getByText("1,240 / 4,120 authors")).toBeTruthy();
  expect(within(runningRow).getByRole("progressbar").getAttribute("aria-valuenow")).toBe("30");
  expect(within(runningRow).getByRole("button", { name: "Cancel" })).toBeTruthy();
  expect(
    within(await rowOf("GAD-7 questionnaire")).getByRole("button", { name: "Resume" }),
  ).toBeTruthy();
  expect(within(await rowOf("Topic modeling")).queryByRole("button")).toBeNull();
});

test("Cancel asks first, then cancels the run", async () => {
  renderPage();

  await userEvent.click(
    within(await rowOf("PHQ-9 questionnaire")).getByRole("button", { name: "Cancel" }),
  );
  const dialog = screen.getByRole("dialog", { name: "Cancel PHQ-9 questionnaire?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Cancel run" }));

  expect(cancelRun).toHaveBeenCalledWith(1, 14);
});

test("Resume continues a failed run without opening it", async () => {
  renderPage();

  await userEvent.click(
    within(await rowOf("GAD-7 questionnaire")).getByRole("button", { name: "Resume" }),
  );

  expect(resumeRun).toHaveBeenCalledWith(1, 12);
  expect(screen.queryByRole("heading", { name: "Run 12" })).toBeNull();
});

test("clicking a run opens its page", async () => {
  renderPage();

  await userEvent.click(await screen.findByRole("gridcell", { name: "Topic modeling" }));

  expect(screen.getByRole("heading", { name: "Run 9" })).toBeTruthy();
});
