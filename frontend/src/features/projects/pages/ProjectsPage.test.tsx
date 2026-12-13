import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import type { components } from "../../../api/schema";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { ProjectsPage } from "./ProjectsPage";

type Project = components["schemas"]["ProjectOut"];

const project: Project = {
  id: 1,
  name: "Depression study",
  created_at: "2026-10-12T09:00:00Z",
  my_role: "member",
};

const projectsPage = (items: Project[]) => ({
  status: 200,
  body: { items, total: items.length, page: 1, page_size: 100 },
});

function OpenedProject() {
  return <h1>Project {useParams().projectId}</h1>;
}

function renderPage(routes: FakeRoutes) {
  const requests = fakeApi(routes);
  render(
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
  return requests;
}

test("lists each project with its created date and my role, and nothing invented", async () => {
  renderPage({
    "GET /api/projects": projectsPage([
      project,
      { ...project, id: 2, name: "Pilot", my_role: null },
    ]),
  });

  const row = (await screen.findByRole("gridcell", { name: "Depression study" })).closest(
    "[role=row]",
  );
  expect(
    within(row as HTMLElement)
      .getAllByRole("gridcell")
      .map((cell) => cell.textContent),
  ).toEqual(["Depression study", "12 Oct 2026", "Member"]);
  const adminRow = screen.getByRole("gridcell", { name: "Pilot" }).closest("[role=row]");
  expect(within(adminRow as HTMLElement).getByText("No role")).toBeTruthy();
  expect(screen.queryByRole("columnheader", { name: "Owner" })).toBeNull();
  expect(screen.queryByRole("columnheader", { name: "Datasets" })).toBeNull();
});

test("clicking a project opens it", async () => {
  renderPage({ "GET /api/projects": projectsPage([project]) });

  await userEvent.click(await screen.findByRole("gridcell", { name: "Depression study" }));

  expect(screen.getByRole("heading", { name: "Project 1" })).toBeTruthy();
});

test("shows the empty state when the user has no projects", async () => {
  renderPage({ "GET /api/projects": projectsPage([]) });

  expect(await screen.findByText("No projects yet")).toBeTruthy();
});

test("shows the error state, and Try again loads the list", async () => {
  let attempts = 0;
  renderPage({
    "GET /api/projects": () =>
      ++attempts === 1
        ? { status: 500, body: { code: "internal_error", message: "Internal server error." } }
        : projectsPage([project]),
  });

  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));

  expect(await screen.findByRole("gridcell", { name: "Depression study" })).toBeTruthy();
});

test("New project asks for a name, creates the project and opens it", async () => {
  const requests = renderPage({
    "GET /api/projects": projectsPage([project]),
    "POST /api/projects": {
      status: 201,
      body: { id: 7, name: "Nurses burnout", created_at: "2026-12-08T09:00:00Z", my_role: "owner" },
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "New project" }));
  const dialog = screen.getByRole("dialog", { name: "New project" });
  const create = within(dialog).getByRole("button", { name: "Create project" });
  expect((create as HTMLButtonElement).disabled).toBe(true);
  await userEvent.type(within(dialog).getByLabelText("Project name"), "Nurses burnout");
  await userEvent.click(create);

  expect(await screen.findByRole("heading", { name: "Project 7" })).toBeTruthy();
  const post = requests.find((request) => request.method === "POST");
  expect(await post?.json()).toEqual({ name: "Nurses burnout" });
});

test("a failed create keeps the dialog open and says so", async () => {
  renderPage({
    "GET /api/projects": projectsPage([project]),
    "POST /api/projects": { status: 500, body: { code: "internal_error", message: "Oops." } },
  });

  await userEvent.click(await screen.findByRole("button", { name: "New project" }));
  const dialog = screen.getByRole("dialog", { name: "New project" });
  await userEvent.type(within(dialog).getByLabelText("Project name"), "Nurses burnout");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create project" }));

  expect(await screen.findByText(/The project wasn't created/)).toBeTruthy();
});
