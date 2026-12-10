import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { createProject, listProjects, type ProjectSummary } from "../api";
import { ProjectsPage } from "./ProjectsPage";

vi.mock("../api");

const project: ProjectSummary = {
  id: 1,
  name: "Depression study",
  created_at: "2026-10-12T09:00:00Z",
  my_role: "member",
  owner_name: "Noa Tal",
  member_count: 4,
  dataset_count: 2,
  last_activity_at: "2026-11-28T15:00:00Z",
};

function OpenedProject() {
  return <h1>Project {useParams().projectId}</h1>;
}

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter>
          <Routes>
            <Route index element={<ProjectsPage />} />
            <Route path="projects/:projectId" element={<OpenedProject />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  vi.mocked(listProjects).mockReset();
  vi.mocked(createProject).mockReset();
});

test("lists each project with its owner, counts and last activity", async () => {
  vi.mocked(listProjects).mockResolvedValue([project]);
  renderPage();

  const row = (await screen.findByRole("gridcell", { name: "Depression study" })).closest(
    "[role=row]",
  );
  expect(
    within(row as HTMLElement)
      .getAllByRole("gridcell")
      .map((cell) => cell.textContent),
  ).toEqual(["Depression study", "Noa Tal", "4", "2", "28 Nov 2026"]);
});

test("clicking a project opens it", async () => {
  vi.mocked(listProjects).mockResolvedValue([project]);
  renderPage();

  await userEvent.click(await screen.findByRole("gridcell", { name: "Depression study" }));

  expect(screen.getByRole("heading", { name: "Project 1" })).toBeTruthy();
});

test("shows the empty state when the user has no projects", async () => {
  vi.mocked(listProjects).mockResolvedValue([]);
  renderPage();

  expect(await screen.findByText("No projects yet")).toBeTruthy();
});

test("New project asks for a name, creates the project and opens it", async () => {
  vi.mocked(listProjects).mockResolvedValue([project]);
  vi.mocked(createProject).mockResolvedValue({ ...project, id: 7, name: "Nurses burnout" });
  renderPage();

  await userEvent.click(screen.getByRole("button", { name: "New project" }));
  const dialog = screen.getByRole("dialog", { name: "New project" });
  const create = within(dialog).getByRole("button", { name: "Create project" });
  expect((create as HTMLButtonElement).disabled).toBe(true);
  await userEvent.type(within(dialog).getByLabelText("Project name"), "Nurses burnout");
  await userEvent.click(create);

  expect(createProject).toHaveBeenCalledWith("Nurses burnout");
  expect(await screen.findByRole("heading", { name: "Project 7" })).toBeTruthy();
});
