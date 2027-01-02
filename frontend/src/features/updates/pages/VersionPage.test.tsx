import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { expectAccessible } from "../../../test/expectAccessible";
import { renderWithProviders } from "../../../test/renderWithProviders";
import type { Release } from "../api";
import { VersionPage } from "./VersionPage";

const release: Release = {
  version: "1.3.0",
  notes: "Faster emotion analysis.\nNothing to do by hand.",
  url: "https://github.com/example/releases/v1.3.0",
  published_at: "2027-01-10T18:00:00Z",
};

function renderPage(routes: FakeRoutes = {}) {
  const requests = fakeApi({
    "GET /api/features": { status: 200, body: [{ key: "update_notice", ready: true }] },
    "GET /api/admin/version": {
      status: 200,
      body: { version: "1.2.0", later_changes: 0, commit: null, update_channel: "releases" },
    },
    "GET /api/admin/update": { status: 200, body: { release, check_failed: false } },
    ...routes,
  });
  const { container } = renderWithProviders(<VersionPage />);
  const asked = () => requests.some(({ url }) => url.endsWith("/api/admin/update"));
  return { container, asked };
}

test("a newer version shows its notes and the command that installs it", async () => {
  const { container } = renderPage();

  expect(await screen.findByRole("heading", { name: "Version 1.3.0 is available" })).toBeTruthy();
  expect(screen.getByText("1.2.0")).toBeTruthy();
  expect(screen.getByText("Released 10 Jan 2027")).toBeTruthy();
  expect(screen.getByText(/Faster emotion analysis/)).toBeTruthy();
  expect(screen.getByText("./setup.sh")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Open on GitHub" }).getAttribute("href")).toBe(
    release.url,
  );
  await expectAccessible(container);
});

test("with nothing newer it says so, and shows no command", async () => {
  renderPage({
    "GET /api/admin/update": { status: 200, body: { release: null, check_failed: false } },
  });

  expect(await screen.findByText(/No newer version was found/)).toBeTruthy();
  expect(screen.queryByText("./setup.sh")).toBeNull();
});

test("when the server could not check it does not say that nothing is newer", async () => {
  renderPage({
    "GET /api/admin/update": { status: 200, body: { release: null, check_failed: true } },
  });

  expect(await screen.findByText(/could not check for new versions/)).toBeTruthy();
  expect(screen.queryByText(/No newer version was found/)).toBeNull();
});

test("with the notice turned off it shows the version and does not check", async () => {
  const { asked } = renderPage({ "GET /api/features": { status: 200, body: [] } });

  expect(await screen.findByText(/check for new versions is off/)).toBeTruthy();
  expect(screen.getByText("1.2.0")).toBeTruthy();
  expect(asked()).toBe(false);
});

test("when the features don't load it says so and can try again", async () => {
  let isDown = true;
  renderPage({
    "GET /api/features": () =>
      isDown
        ? { status: 500, body: { code: "internal_error", message: "Error" } }
        : { status: 200, body: [{ key: "update_notice", ready: true }] },
  });

  expect(await screen.findByText(/check for a new version didn't load/)).toBeTruthy();
  isDown = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await screen.findByText("./setup.sh")).toBeTruthy();
});

test("an installation that follows main shows the last version and the changes after it", async () => {
  renderPage({
    "GET /api/admin/version": {
      status: 200,
      body: { version: "1.2.0", later_changes: 5, commit: "abc1234", update_channel: "main" },
    },
    "GET /api/admin/update": { status: 200, body: { release: null, check_failed: false } },
  });

  expect(await screen.findByText(/before they come out in a version/)).toBeTruthy();
  expect(screen.getByText("1.2.0 + 5 newer changes")).toBeTruthy();
  expect(screen.getByText("abc1234")).toBeTruthy();
});

test("before the first version it says so, and shows which code runs", async () => {
  renderPage({
    "GET /api/admin/version": {
      status: 200,
      body: { version: null, later_changes: 0, commit: "abc1234", update_channel: "main" },
    },
  });

  expect(await screen.findByText("From before the first version")).toBeTruthy();
  expect(screen.getByText("abc1234")).toBeTruthy();
});
