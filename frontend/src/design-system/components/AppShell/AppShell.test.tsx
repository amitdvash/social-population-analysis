import { hexToRgb, ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, test, vi } from "vitest";

import { mockScreenWidth } from "../../../shared/mockScreenWidth";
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
  for (const name of ["Projects", "Settings", "Admin"]) {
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

test("the top bar shows the user's initial and name", () => {
  renderAt("/", <AppShell user={{ ...ADMIN, name: "omri" }}>Page</AppShell>);

  expect(screen.getByText("O")).toBeTruthy();
  expect(screen.getByText("omri")).toBeTruthy();
});

test("the Log out button logs out in one click", async () => {
  const onLogOut = vi.fn();
  renderAt("/", <AppShell user={{ ...ADMIN, onLogOut }}>Page</AppShell>);

  await userEvent.click(screen.getByRole("button", { name: "Log out" }));

  expect(onLogOut).toHaveBeenCalledOnce();
});

test("the logo links to the home page", async () => {
  renderAt(
    "/settings",
    <AppShell>
      <Routes>
        <Route path="/" element="Home page" />
        <Route path="/settings" element="Settings page" />
      </Routes>
    </AppShell>,
  );

  await userEvent.click(screen.getByRole("link", { name: "Population Analysis" }));

  expect(screen.getByRole("main").textContent).toBe("Home page");
});

test("a user who is not an admin sees no Admin link", () => {
  renderAt("/", <AppShell user={{ ...ADMIN, isAdmin: false }}>Page</AppShell>);

  const main = within(screen.getByRole("navigation", { name: "Main" }));
  expect(main.getByRole("link", { name: "Settings" })).toBeTruthy();
  expect(main.queryByRole("link", { name: "Admin" })).toBeNull();
});

describe("on a phone", () => {
  test("the menus move behind a menu button; the top bar keeps the project and the user", () => {
    mockScreenWidth(360);
    renderAt(
      "/overview",
      <AppShell user={ADMIN} projectName="Depression study" navItems={NAV_ITEMS}>
        Page
      </AppShell>,
    );

    expect(screen.getByRole("button", { name: "Open menu" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
    expect(screen.getByText("Project: Depression study")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Log out" })).toBeTruthy();
  });

  test("the user's name is hidden from sight only, so screen readers still get it", () => {
    mockScreenWidth(360);
    renderAt("/", <AppShell user={ADMIN}>Page</AppShell>);

    const name = screen.getByText("Omri");

    expect(getComputedStyle(name).display).not.toBe("none");
    expect(name.closest("[aria-hidden]")).toBeNull();
  });

  test("the menu button opens a drawer with the project's menu and the global links", async () => {
    mockScreenWidth(360);
    renderAt(
      "/overview",
      <AppShell user={ADMIN} navItems={NAV_ITEMS}>
        Page
      </AppShell>,
    );

    await userEvent.click(screen.getByRole("button", { name: "Open menu" }));

    const project = within(screen.getByRole("navigation", { name: "Project" }));
    expect(project.getByRole("link", { name: "Overview" }).getAttribute("aria-current")).toBe(
      "page",
    );
    expect(project.getByRole("link", { name: "Runs 2" })).toBeTruthy();
    const main = within(screen.getByRole("navigation", { name: "Main" }));
    expect(main.getByRole("link", { name: "Admin" })).toBeTruthy();
  });

  test("choosing a page in the drawer goes there and closes the drawer", async () => {
    mockScreenWidth(360);
    renderAt(
      "/overview",
      <AppShell navItems={NAV_ITEMS}>
        <Routes>
          <Route path="/overview" element="Overview page" />
          <Route path="/datasets" element="Datasets page" />
        </Routes>
      </AppShell>,
    );

    await userEvent.click(screen.getByRole("button", { name: "Open menu" }));
    await userEvent.click(screen.getByRole("link", { name: "Datasets" }));

    await waitFor(() => expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull());
    expect(screen.getByRole("main").textContent).toBe("Datasets page");
  });

  test("Escape closes the drawer", async () => {
    mockScreenWidth(360);
    renderAt("/overview", <AppShell navItems={NAV_ITEMS}>Page</AppShell>);

    await userEvent.click(screen.getByRole("button", { name: "Open menu" }));
    await userEvent.keyboard("{Escape}");

    await waitFor(() => expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull());
  });
});

test("on a desktop there is no menu button", () => {
  renderAt("/overview", <AppShell navItems={NAV_ITEMS}>Page</AppShell>);

  expect(screen.queryByRole("button", { name: "Open menu" })).toBeNull();
});

test("a drawer left open while the screen grows past md stays closed when it shrinks back", async () => {
  mockScreenWidth(360);
  renderAt("/overview", <AppShell navItems={NAV_ITEMS}>Page</AppShell>);
  await userEvent.click(screen.getByRole("button", { name: "Open menu" }));

  act(() => mockScreenWidth(1440));
  act(() => mockScreenWidth(360));

  expect(screen.getByRole("button", { name: "Open menu" }).getAttribute("aria-expanded")).toBe(
    "false",
  );
  expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull();
});
