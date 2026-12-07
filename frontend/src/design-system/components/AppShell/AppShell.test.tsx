import { hexToRgb, ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test, vi } from "vitest";

import { theme, tokens } from "../../theme";
import { AppShell, type NavItem } from "./AppShell";

const NAV_ITEMS: NavItem[] = [
  { label: "Overview", to: "/overview" },
  { label: "Datasets", to: "/datasets" },
  { label: "Runs", to: "/runs", badgeCount: 2 },
];

function renderAt(url: string, ui: React.ReactElement) {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={[url]}>{ui}</MemoryRouter>
    </ThemeProvider>,
  );
}

const ADMIN = { name: "Omri", isAdmin: true, onLogOut: () => undefined };

test("shows the app name, the global links and the page inside main", () => {
  renderAt("/", <AppShell user={ADMIN}>Page content</AppShell>);

  expect(screen.getByRole("link", { name: "Population Analysis" })).toBeTruthy();
  const main = within(screen.getByRole("navigation", { name: "Main" }));
  for (const name of ["Projects", "Questionnaire library", "Settings", "Admin"]) {
    expect(main.getByRole("link", { name })).toBeTruthy();
  }
  expect(screen.getByRole("main").textContent).toBe("Page content");
});

test("outside a project there is no project name and no project menu", () => {
  renderAt("/", <AppShell>Page</AppShell>);

  expect(screen.queryByText(/^Project:/)).toBeNull();
  expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull();
});

test("inside a project, the top bar shows its name", () => {
  renderAt("/datasets", <AppShell projectName="Depression study">Page</AppShell>);

  expect(screen.getByText("Project: Depression study")).toBeTruthy();
});

test("the menu marks the item for the current URL, including its sub-pages", () => {
  renderAt("/datasets/upload", <AppShell navItems={NAV_ITEMS}>Page</AppShell>);

  const menu = within(screen.getByRole("navigation", { name: "Project" }));
  expect(menu.getByRole("link", { name: "Datasets" }).getAttribute("aria-current")).toBe("page");
  expect(menu.getByRole("link", { name: "Overview" }).getAttribute("aria-current")).toBeNull();
});

test("clicking a menu item makes it the current page", async () => {
  renderAt("/overview", <AppShell navItems={NAV_ITEMS}>Page</AppShell>);
  const menu = within(screen.getByRole("navigation", { name: "Project" }));

  await userEvent.click(menu.getByRole("link", { name: "Datasets" }));

  expect(menu.getByRole("link", { name: "Datasets" }).getAttribute("aria-current")).toBe("page");
  expect(menu.getByRole("link", { name: "Overview" }).getAttribute("aria-current")).toBeNull();
});

test("a menu item shows its count badge", () => {
  renderAt("/overview", <AppShell navItems={NAV_ITEMS}>Page</AppShell>);

  const menu = within(screen.getByRole("navigation", { name: "Project" }));
  expect(menu.getByRole("link", { name: "Runs 2" })).toBeTruthy();
});

test("the app name stays white on the dark top bar, not the grey of titles", () => {
  renderAt("/", <AppShell>Page content</AppShell>);

  const name = screen.getByText("Population Analysis");

  expect(getComputedStyle(name).color).toBe(hexToRgb(tokens.color.surface));
});

test("the top bar shows the user's name, whose menu has Log out", async () => {
  const onLogOut = vi.fn();
  renderAt("/", <AppShell user={{ ...ADMIN, onLogOut }}>Page</AppShell>);

  expect(screen.getByText("Omri")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Omri" }));
  await userEvent.click(screen.getByRole("menuitem", { name: "Log out" }));
  expect(onLogOut).toHaveBeenCalledOnce();
});

test("a user who is not an admin sees no Admin link", () => {
  renderAt("/", <AppShell user={{ ...ADMIN, isAdmin: false }}>Page</AppShell>);

  const main = within(screen.getByRole("navigation", { name: "Main" }));
  expect(main.getByRole("link", { name: "Settings" })).toBeTruthy();
  expect(main.queryByRole("link", { name: "Admin" })).toBeNull();
});
