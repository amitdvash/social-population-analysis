import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { Project } from "../api";
import { ProjectContext } from "../project";
import { ProjectOverviewPage } from "./ProjectOverviewPage";

function renderPage(project: Project) {
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1"]}>
          <ProjectContext.Provider value={project}>
            <Routes>
              <Route path="projects/:projectId" element={<ProjectOverviewPage />} />
            </Routes>
          </ProjectContext.Provider>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const project: Project = {
  id: 1,
  name: "Depression study",
  created_at: "2026-10-12T09:00:00Z",
  my_role: "member",
};

test("shows the real project name, date and role, and empty sections instead of invented numbers", () => {
  renderPage(project);

  expect(screen.getByRole("heading", { level: 1, name: "Depression study" })).toBeTruthy();
  expect(screen.getByText("Created 12 Oct 2026 · Your role: Member")).toBeTruthy();
  expect(screen.getAllByText("Nothing to show yet")).toHaveLength(3);
  expect(screen.queryByRole("grid")).toBeNull();
  expect(screen.getByRole("link", { name: "Upload dataset" }).getAttribute("href")).toBe(
    "/projects/1/datasets/upload",
  );
});

test("an admin who is not a member sees no role", () => {
  renderPage({ ...project, my_role: null });

  expect(screen.getByText("Created 12 Oct 2026 · Your role: No role")).toBeTruthy();
});
