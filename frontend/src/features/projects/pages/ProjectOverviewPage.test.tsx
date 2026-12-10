import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { getProjectOverview, type ProjectOverview } from "../api";
import { ProjectOverviewPage } from "./ProjectOverviewPage";

vi.mock("../api");

const overview: ProjectOverview = {
  project: {
    id: 1,
    name: "Depression study",
    created_at: "2026-10-12T09:00:00Z",
    my_role: "member",
    owner_name: "Noa Tal",
    member_count: 4,
    dataset_count: 2,
    last_activity_at: "2026-11-28T15:00:00Z",
  },
  author_count: 14408,
  run_count: 9,
  running_count: 2,
  questionnaires_used: ["PHQ-9", "GAD-7"],
  recent_runs: [
    { id: 12, name: "GAD-7 questionnaire", status: "failed", started_at: "2026-12-01T10:00:00Z" },
  ],
  datasets: [{ id: 1, name: "pandora_v1", authors: 10288, posts: 3104552 }],
};

test("shows the project's counts, recent runs and datasets", async () => {
  vi.mocked(getProjectOverview).mockResolvedValue(overview);
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1"]}>
          <Routes>
            <Route path="projects/:projectId" element={<ProjectOverviewPage />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );

  expect(await screen.findByRole("heading", { level: 1, name: "Depression study" })).toBeTruthy();
  expect(getProjectOverview).toHaveBeenCalledWith(1);
  expect(screen.getByText("Owner: Noa Tal · 4 members · created 12 Oct 2026")).toBeTruthy();
  expect(screen.getByText("14,408 authors in total")).toBeTruthy();
  expect(screen.getByText("PHQ-9, GAD-7")).toBeTruthy();
  const run = screen.getByRole("gridcell", { name: "GAD-7 questionnaire" }).closest("[role=row]");
  expect(within(run as HTMLElement).getByText("Failed")).toBeTruthy();
  expect(screen.getByRole("gridcell", { name: "3,104,552" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Upload dataset" }).getAttribute("href")).toBe(
    "/projects/1/datasets/upload",
  );
});
