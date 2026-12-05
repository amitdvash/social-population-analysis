import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";

import { theme } from "../design-system/theme";
import { AppRoutes } from "./AppRoutes";

function renderAt(path: string) {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </ThemeProvider>,
  );
}

const currentMenuItem = () =>
  screen.getByRole("navigation", { name: "Project" }).querySelector("[aria-current=page]")
    ?.textContent;

test("the home page is the projects list, with no project menu", async () => {
  renderAt("/");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Projects");
  expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull();
  expect(await screen.findByText("Omri")).toBeTruthy();
});

test("a project's address opens its Overview, with the project in the top bar", async () => {
  renderAt("/projects/1");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Depression study");
  expect(screen.getByRole("button", { name: /Project: Depression study/ })).toBeTruthy();
  expect(currentMenuItem()).toBe("Overview");
});

test("a project page marks only its own menu item as current", async () => {
  renderAt("/projects/1/datasets");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Datasets");
  expect(currentMenuItem()).toBe("Datasets");
});

test("the project switcher lists the user's projects and opens the one chosen", async () => {
  renderAt("/projects/1");

  await userEvent.click(await screen.findByRole("button", { name: /Project: Depression study/ }));
  await userEvent.click(screen.getByRole("menuitem", { name: "Wildfire firefighters" }));

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe(
    "Wildfire firefighters",
  );
});

test("a project that doesn't exist says so, with a way back", async () => {
  renderAt("/projects/99");

  expect(await screen.findByText("Project not found")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Back to Projects" }).getAttribute("href")).toBe("/");
});

test("/login shows the login page without the app shell", async () => {
  renderAt("/login");

  expect(await screen.findByRole("heading", { level: 1, name: "Log in" })).toBeTruthy();
  expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
});

test("/kit shows the component gallery while developing", async () => {
  renderAt("/kit");

  expect(await screen.findByRole("heading", { level: 1, name: "UI kit" })).toBeTruthy();
});

test("a page that doesn't exist says so, inside the shell, with a way back", async () => {
  renderAt("/nowhere");

  expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeTruthy();
  const main = screen.getByRole("navigation", { name: "Main" });
  expect(within(main).getByRole("link", { name: "Projects" })).toBeTruthy();
});

test("the Runs menu item counts the project's active runs", async () => {
  renderAt("/projects/1");

  const runs = await screen.findByRole("link", { name: "Runs 2" });
  expect(runs.getAttribute("href")).toBe("/projects/1/runs");
});

test.each([
  ["/settings", "Settings"],
  ["/admin", "Users"],
  ["/questionnaires", "Questionnaire library"],
])("%s opens %s outside any project", async (path, heading) => {
  renderAt(path);

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe(heading);
  expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull();
});

test("the upload wizard opens inside the project, with Datasets still current", async () => {
  renderAt("/projects/1/datasets/upload");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Upload dataset");
  expect(currentMenuItem()).toBe("Datasets");
});
