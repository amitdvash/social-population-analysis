import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { api, unwrap } from "../api/client";
import { aProfile, fakeApi, notLoggedIn, type FakeRoutes } from "../api/fakeApi";
import { ToastProvider } from "../design-system";
import { theme } from "../design-system/theme";
import { TestQueryProvider } from "../test/TestQueryProvider";
import { SessionProvider } from "../features/accounts/SessionProvider";
import { mockElementWidths } from "../shared/mockElementWidths";
import { AppRoutes } from "./AppRoutes";

const depression = {
  id: 1,
  name: "Depression study",
  created_at: "2026-10-12T09:00:00Z",
  my_role: "member",
};
const wildfire = {
  id: 3,
  name: "Wildfire firefighters",
  created_at: "2026-11-20T09:00:00Z",
  my_role: "owner",
};

const noDatasets = { status: 200, body: { items: [], total: 0, page: 1, page_size: 100 } };

const loggedIn: FakeRoutes = {
  "GET /api/auth/me": { status: 200, body: aProfile() },
  "GET /api/projects": {
    status: 200,
    body: { items: [depression, wildfire], total: 2, page: 1, page_size: 100 },
  },
  "GET /api/projects/1": { status: 200, body: depression },
  // Topics is off on this server.
  "GET /api/features": {
    status: 200,
    body: [
      { key: "emotions", ready: true, reason: null },
      { key: "questionnaires", ready: true, reason: null },
    ],
  },
  "GET /api/projects/3": { status: 200, body: wildfire },
  "GET /api/projects/1/jobs": {
    status: 200,
    body: { items: [], total: 2, page: 1, page_size: 1 },
  },
  "GET /api/projects/1/datasets": noDatasets,
  "GET /api/projects/3/datasets": noDatasets,
  "GET /api/projects/98": {
    status: 403,
    body: { code: "project_access_denied", message: "You do not have access to this project." },
  },
  "GET /api/projects/99": {
    status: 404,
    body: { code: "project_not_found", message: "Project not found." },
  },
};

function renderAt(path: string) {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <ToastProvider>
          <SessionProvider>
            <MemoryRouter initialEntries={[path]}>
              <AppRoutes />
            </MemoryRouter>
          </SessionProvider>
        </ToastProvider>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const heading = async () => (await screen.findByRole("heading", { level: 1 })).textContent;

async function logIn() {
  await userEvent.type(await screen.findByLabelText("Email"), "omri.h@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "the-password");
  await userEvent.click(screen.getByRole("button", { name: "Log in" }));
}

async function changePassword() {
  await userEvent.type(await screen.findByLabelText("Current password"), "temporary-password");
  await userEvent.type(screen.getByLabelText("New password"), "a-long-new-password");
  await userEvent.type(screen.getByLabelText("Repeat the new password"), "a-long-new-password");
  await userEvent.click(screen.getByRole("button", { name: "Change password" }));
}

beforeEach(() => {
  fakeApi(loggedIn);
});

afterEach(() => vi.useRealTimers());

const currentMenuItem = () =>
  screen.getByRole("navigation", { name: "Project" }).querySelector("[aria-current=page]")
    ?.textContent;

test("the home page is the projects list, with no project menu", async () => {
  renderAt("/");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Projects");
  expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull();
  expect(await screen.findByText("Omri")).toBeTruthy();
});

test("a project's address opens its Statistics, with the project in the top bar", async () => {
  renderAt("/projects/1");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Statistics");
  expect(screen.getByRole("button", { name: /Project: Depression study/ })).toBeTruthy();
  expect(currentMenuItem()).toBe("Statistics");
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

  expect(
    await screen.findByRole("button", { name: /Project: Wildfire firefighters/ }),
  ).toBeTruthy();
  expect(await heading()).toBe("Statistics");
});

test("a project that doesn't exist says so, with a way back and no project data", async () => {
  renderAt("/projects/99");

  expect(await screen.findByText("Project not found")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Back to Projects" }).getAttribute("href")).toBe("/");
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
});

test("a project I have no access to says so, with a way back", async () => {
  renderAt("/projects/98");

  expect(await screen.findByText("No access to this project")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Back to Projects" }).getAttribute("href")).toBe("/");
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("a project that fails to load for another reason offers Try again", async () => {
  let attempts = 0;
  fakeApi({
    ...loggedIn,
    "GET /api/projects/1": () =>
      ++attempts === 1
        ? { status: 500, body: { code: "internal_error", message: "Internal server error." } }
        : { status: 200, body: depression },
  });
  renderAt("/projects/1");

  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Statistics");
});

test("/login shows the login page without the app shell", async () => {
  fakeApi({ "GET /api/auth/me": notLoggedIn });
  renderAt("/login");

  expect(await screen.findByRole("heading", { level: 1, name: "Log in" })).toBeTruthy();
  expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
});

test("/kit shows the component gallery while developing", async () => {
  // Its LineChart measures itself, and jsdom has no ResizeObserver.
  mockElementWidths(() => 0);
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
  const requests = fakeApi(loggedIn);
  renderAt("/projects/1");

  const runs = await screen.findByRole("link", { name: "Runs 2" });
  expect(runs.getAttribute("href")).toBe("/projects/1/runs");
  const jobsRequest = new URL(requests.find((request) => request.url.includes("/jobs"))!.url);
  expect(jobsRequest.searchParams.getAll("status")).toEqual(["queued", "running"]);
  expect(jobsRequest.searchParams.get("page_size")).toBe("1");
});

test("the Runs count refreshes while runs are active and stops at zero", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let active = 2;
  const requests = fakeApi({
    ...loggedIn,
    "GET /api/projects/1/jobs": () => ({
      status: 200,
      body: { items: [], total: active, page: 1, page_size: 1 },
    }),
  });
  const jobRequests = () => requests.filter((request) => request.url.includes("/jobs")).length;
  renderAt("/projects/1");
  await screen.findByRole("link", { name: "Runs 2" });

  active = 1;
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByRole("link", { name: "Runs 1" })).toBeTruthy();

  active = 0;
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByRole("link", { name: "Runs" })).toBeTruthy();
  const callsAtZero = jobRequests();
  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(jobRequests()).toBe(callsAtZero);
});

test.each([
  ["/settings", "Settings"],
  ["/admin", "Users"],
  ["/admin/features", "Features"],
  ["/admin/version", "Version"],
])("%s opens %s outside any project", async (path, heading) => {
  renderAt(path);

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe(heading);
  expect(screen.queryByRole("navigation", { name: "Project" })).toBeNull();
});

test("a feature that is off has no menu item, and its pages say it isn't available", async () => {
  renderAt("/projects/1/topics");

  expect(await screen.findByRole("heading", { name: "Not available" })).toBeTruthy();
  const menu = within(screen.getByRole("navigation", { name: "Project" }));
  expect(await menu.findByRole("link", { name: "Emotions" })).toBeTruthy();
  expect(menu.queryByRole("link", { name: "Topics" })).toBeNull();
});

test("the admin pages have a tab each, and the current one is selected", async () => {
  renderAt("/admin/features");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Features");
  expect(screen.getByRole("tab", { name: "Features" }).getAttribute("aria-selected")).toBe("true");
  await userEvent.click(screen.getByRole("tab", { name: "Users" }));
  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Users");
});

const newVersion: FakeRoutes = {
  ...loggedIn,
  "GET /api/features": {
    status: 200,
    body: [{ key: "update_notice", ready: true, reason: null }],
  },
  "GET /api/admin/version": {
    status: 200,
    body: { version: "1.2.0", later_changes: 0, commit: null, update_channel: "releases" },
  },
  "GET /api/admin/update": {
    status: 200,
    body: {
      release: {
        version: "1.3.0",
        notes: "Faster.",
        url: "https://github.com/example",
        published_at: "2027-01-10T08:00:00Z",
      },
      check_failed: false,
    },
  },
};

test("an admin is told about a new version, with a link to how to install it", async () => {
  fakeApi(newVersion);
  renderAt("/");

  expect(await screen.findByText(/Version 1\.3\.0 is available\./)).toBeTruthy();
  await userEvent.click(screen.getByRole("link", { name: /how to install it/ }));

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Version");
  expect(await screen.findByText("./setup.sh")).toBeTruthy();
  // The page itself says it, so the notice above it is gone.
  expect(screen.queryByText(/Version 1\.3\.0 is available\./)).toBeNull();
});

test("turning the notice off removes it at once", async () => {
  let isOn = true;
  const feature = {
    key: "update_notice",
    name: "New version notice",
    description: "Tells admins about a new version.",
    reason: null,
    setup_progress: null,
    can_run_setup: false,
  };
  const state = () => ({ ...feature, enabled: isOn, status: isOn ? "ready" : "off" });
  fakeApi({
    ...newVersion,
    "GET /api/features": () => ({
      status: 200,
      body: isOn ? [{ key: "update_notice", ready: true, reason: null }] : [],
    }),
    "GET /api/admin/features": () => ({ status: 200, body: [state()] }),
    "PATCH /api/admin/features/update_notice": () => {
      isOn = false;
      return { status: 200, body: state() };
    },
  });
  renderAt("/admin/features");

  expect(await screen.findByText(/Version 1\.3\.0 is available\./)).toBeTruthy();
  await userEvent.click(await screen.findByRole("button", { name: "Turn off" }));
  const dialog = within(await screen.findByRole("dialog"));
  await userEvent.click(dialog.getByRole("button", { name: "Turn off" }));

  await waitFor(() => expect(screen.queryByText(/Version 1\.3\.0 is available\./)).toBeNull());
});

test("a researcher is not told about a new version", async () => {
  const requests = fakeApi({
    ...newVersion,
    "GET /api/auth/me": { status: 200, body: aProfile({ role: "user" }) },
  });
  renderAt("/");

  expect(await screen.findByText("Depression study")).toBeTruthy();
  expect(requests.some(({ url }) => url.endsWith("/api/admin/update"))).toBe(false);
  expect(screen.queryByText(/is available/)).toBeNull();
});

test("the old run form's address opens the runs list", async () => {
  fakeApi(loggedIn);
  renderAt("/projects/1/questionnaires/new");

  expect(await screen.findByRole("heading", { level: 1, name: "Questionnaires" })).toBeTruthy();
});

test("the questionnaire library opens inside the project, with Questionnaires still current", async () => {
  renderAt("/projects/1/questionnaires/library");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe(
    "Questionnaire library",
  );
  expect(currentMenuItem()).toBe("Questionnaires");
});

test("the upload wizard opens inside the project, with Datasets still current", async () => {
  renderAt("/projects/1/datasets/upload");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Upload dataset");
  expect(currentMenuItem()).toBe("Datasets");
});

test("a logged-out user goes to the login page, and back to their page after logging in", async () => {
  fakeApi({
    ...loggedIn,
    "GET /api/auth/me": notLoggedIn,
    "POST /api/auth/login": { status: 200, body: aProfile() },
  });
  renderAt("/projects/1/datasets");

  expect(await heading()).toBe("Log in");
  await logIn();

  expect(await heading()).toBe("Datasets");
});

test("a logged-in user who opens /login goes to the projects list", async () => {
  renderAt("/login");

  expect(await heading()).toBe("Projects");
});

test("a temporary password locks every page on the password change until it is replaced", async () => {
  fakeApi({
    "GET /api/auth/me": { status: 200, body: aProfile({ must_change_password: true }) },
    "POST /api/auth/change-password": { status: 204 },
  });
  renderAt("/settings");

  expect(await heading()).toBe("Choose a new password");
  expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();

  await changePassword();

  expect(await heading()).toBe("Settings");
});

test("logging in with a temporary password opens the password change", async () => {
  fakeApi({
    "GET /api/auth/me": notLoggedIn,
    "POST /api/auth/login": { status: 200, body: aProfile({ must_change_password: true }) },
  });
  renderAt("/");

  await logIn();

  expect(await heading()).toBe("Choose a new password");
});

test("the API asking for a password change opens the password change", async () => {
  fakeApi({
    ...loggedIn,
    "GET /api/projects": {
      status: 403,
      body: { code: "password_change_required", message: "Change your password to continue." },
    },
  });
  renderAt("/");
  expect(await heading()).toBe("Projects");

  await act(() => unwrap(api.GET("/api/projects")).catch(() => undefined));

  expect(await heading()).toBe("Choose a new password");
});

test("a 401 from any call sends the user to log in, and back to their page after", async () => {
  fakeApi({
    ...loggedIn,
    "GET /api/projects": notLoggedIn,
    "POST /api/auth/login": { status: 200, body: aProfile() },
  });
  renderAt("/settings");
  expect(await heading()).toBe("Settings");

  await act(() => unwrap(api.GET("/api/projects")).catch(() => undefined));
  expect(await heading()).toBe("Log in");
  await logIn();

  expect(await heading()).toBe("Settings");
});

test("Log out ends the session and opens the login page", async () => {
  const requests = fakeApi({ ...loggedIn, "POST /api/auth/logout": { status: 204 } });
  renderAt("/settings");

  await userEvent.click(await screen.findByRole("button", { name: "Log out" }));

  expect(await heading()).toBe("Log in");
  expect(requests.map((request) => request.url)).toContainEqual(
    expect.stringContaining("/api/auth/logout"),
  );
});

test("the forgot password page opened directly shows its form once the session check fails", async () => {
  fakeApi({
    "GET /api/auth/me": notLoggedIn,
    "GET /api/auth/options": { status: 200, body: { password_reset_enabled: true } },
  });
  // The session check's 401 arrives while the options request is still in flight, as on
  // a real network: the page has already asked for its options by then.
  const delays: Record<string, number> = { "/api/auth/me": 50, "/api/auth/options": 150 };
  const answer = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, init) => {
    const delay = delays[new URL((input as Request).url).pathname] ?? 0;
    await new Promise((resolve) => setTimeout(resolve, delay));
    return answer(input, init);
  });
  renderAt("/forgot-password");

  expect(await screen.findByLabelText("Email", {}, { timeout: 2000 })).toBeTruthy();
});

test("Log out forgets everything loaded for the user, so the next one never sees it", async () => {
  fakeApi({ ...loggedIn, "POST /api/auth/logout": { status: 204 } });
  const queryClient = new QueryClient();
  render(
    <ThemeProvider theme={theme}>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <SessionProvider>
            <MemoryRouter initialEntries={["/"]}>
              <AppRoutes />
            </MemoryRouter>
          </SessionProvider>
        </ToastProvider>
      </QueryClientProvider>
    </ThemeProvider>,
  );
  expect(await heading()).toBe("Projects");
  // The heading renders before the projects request has resolved.
  await waitFor(() => expect(queryClient.getQueryData(["projects"])).toBeDefined());

  await userEvent.click(await screen.findByRole("button", { name: "Log out" }));

  expect(await heading()).toBe("Log in");
  // The login page loads its own public options again; nothing of the user's is left.
  const userQueries = queryClient
    .getQueryCache()
    .getAll()
    .filter((query) => query.queryKey[0] !== "authOptions");
  expect(userQueries).toEqual([]);
});

test("a normal user sees no Admin link, and /admin says they have no access", async () => {
  fakeApi({ "GET /api/auth/me": { status: 200, body: aProfile({ role: "user" }) } });
  renderAt("/admin");

  expect(await screen.findByText("No access")).toBeTruthy();
  expect(screen.queryByRole("heading", { level: 1, name: "Users" })).toBeNull();
  const main = within(screen.getByRole("navigation", { name: "Main" }));
  expect(main.queryByRole("link", { name: "Admin" })).toBeNull();
});

test("when the login check fails, the page says so and Try again checks again", async () => {
  let attempts = 0;
  fakeApi({
    "GET /api/auth/me": () =>
      ++attempts === 1
        ? { status: 500, body: { code: "internal_error", message: "Internal server error." } }
        : { status: 200, body: aProfile() },
  });
  renderAt("/settings");

  expect(await screen.findByText("Couldn't check your login")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await heading()).toBe("Settings");
});

test("a failed Log out says so and keeps the user logged in", async () => {
  fakeApi({ ...loggedIn, "POST /api/auth/logout": { status: 502 } });
  renderAt("/settings");

  await userEvent.click(await screen.findByRole("button", { name: "Log out" }));

  expect(
    await screen.findByText("Couldn't log out. Check your connection and try again."),
  ).toBeTruthy();
  expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeTruthy();
});
