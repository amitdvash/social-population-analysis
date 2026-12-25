import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { expectAccessible } from "../../../test/expectAccessible";
import { renderWithProviders } from "../../../test/renderWithProviders";
import type { Feature } from "../api";
import { FeaturesPage } from "./FeaturesPage";

const emotions: Feature = {
  key: "emotions",
  name: "Emotions and sentiment",
  description: "Scores every post for 28 emotions and for sentiment, with local models.",
  enabled: true,
  status: "setting_up",
  reason: null,
  setup_progress: { done: 3, total: 6 },
  can_run_setup: false,
};
const topics: Feature = {
  key: "topics",
  name: "Topic modeling",
  description: "Finds the topics that a dataset's posts talk about.",
  enabled: false,
  status: "off",
  reason: null,
  setup_progress: null,
  can_run_setup: false,
};
const email: Feature = {
  key: "password_reset_email",
  name: "Password reset by email",
  description: "Users who forgot their password get a reset link by email.",
  enabled: true,
  status: "needs_setup",
  reason: "Set SMTP_HOST in the server's .env file, then restart the server.",
  setup_progress: null,
  can_run_setup: false,
};

function renderPage(routes: FakeRoutes = {}) {
  const requests = fakeApi({
    "GET /api/admin/features": { status: 200, body: [emotions, topics, email] },
    ...routes,
  });
  const { container } = renderWithProviders(<FeaturesPage />);
  return { requests, container };
}

const rowOf = async (name: string) =>
  (await screen.findByText(name)).closest("[role=row]") as HTMLElement;

test("each feature shows its status, why it needs setup, and the setup's progress", async () => {
  const { container } = renderPage();

  const emotionsRow = within(await rowOf("Emotions and sentiment"));
  expect(emotionsRow.getByText("Setting up")).toBeTruthy();
  expect(emotionsRow.getByText("3 / 6")).toBeTruthy();
  expect(
    emotionsRow.getByRole("progressbar", { name: "Setting up Emotions and sentiment" }),
  ).toBeTruthy();
  const emailRow = within(await rowOf("Password reset by email"));
  expect(emailRow.getByText("Needs setup")).toBeTruthy();
  expect(emailRow.getByText(email.reason ?? "")).toBeTruthy();
  const topicsRow = within(await rowOf("Topic modeling"));
  expect(topicsRow.getByText("Off")).toBeTruthy();
  expect(topicsRow.getByRole("button", { name: "Turn on" })).toBeTruthy();
  await expectAccessible(container);
});

test("Turn on turns the feature on at once", async () => {
  const { requests } = renderPage({
    "PATCH /api/admin/features/topics": { status: 200, body: { ...topics, status: "ready" } },
  });

  await userEvent.click(
    within(await rowOf("Topic modeling")).getByRole("button", { name: "Turn on" }),
  );

  await waitFor(() => expect(requests.some((request) => request.method === "PATCH")).toBe(true));
  const patch = requests.find((request) => request.method === "PATCH");
  expect(await patch?.json()).toEqual({ enabled: true });
});

test("a feature whose setup failed offers Run setup, which turns it on again", async () => {
  const failed: Feature = {
    ...emotions,
    status: "needs_setup",
    reason: "The setup failed: Could not download a file.",
    setup_progress: null,
    can_run_setup: true,
  };
  const { requests } = renderPage({
    "GET /api/admin/features": { status: 200, body: [failed, topics, email] },
    "PATCH /api/admin/features/emotions": { status: 200, body: { ...emotions } },
  });

  const row = within(await rowOf("Emotions and sentiment"));
  expect(row.getByText("The setup failed: Could not download a file.")).toBeTruthy();
  await userEvent.click(row.getByRole("button", { name: "Run setup" }));

  await waitFor(() => expect(requests.some((request) => request.method === "PATCH")).toBe(true));
  const patch = requests.find((request) => request.method === "PATCH");
  expect(await patch?.json()).toEqual({ enabled: true });
  expect(
    within(await rowOf("Password reset by email")).queryByRole("button", { name: "Run setup" }),
  ).toBeNull();
});

test("Turn off asks first, says the data stays, and then turns it off", async () => {
  const { requests } = renderPage({
    "PATCH /api/admin/features/emotions": { status: 200, body: { ...emotions, status: "off" } },
  });

  await userEvent.click(
    within(await rowOf("Emotions and sentiment")).getByRole("button", { name: "Turn off" }),
  );
  const dialog = within(await screen.findByRole("dialog"));
  expect(dialog.getByText(/Its results stay/)).toBeTruthy();
  expect(requests.some((request) => request.method === "PATCH")).toBe(false);
  await userEvent.click(dialog.getByRole("button", { name: "Turn off" }));

  const patch = requests.find((request) => request.method === "PATCH");
  expect(await patch?.json()).toEqual({ enabled: false });
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("a change that fails says so and keeps the dialog open", async () => {
  renderPage({ "PATCH /api/admin/features/emotions": { status: 503, body: {} } });

  await userEvent.click(
    within(await rowOf("Emotions and sentiment")).getByRole("button", { name: "Turn off" }),
  );
  await userEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", { name: "Turn off" }),
  );

  expect(
    await within(screen.getByRole("dialog")).findByText(/Emotions and sentiment wasn't turned off/),
  ).toBeTruthy();
});

test("when the setup can't be queued, the page says the feature is on and shows its state", async () => {
  let turnedOn = false;
  renderPage({
    "GET /api/admin/features": () => ({
      status: 200,
      body: turnedOn
        ? [
            {
              ...emotions,
              status: "needs_setup",
              reason: "The setup failed: The job queue is unavailable.",
              setup_progress: null,
              can_run_setup: true,
            },
            topics,
            email,
          ]
        : [{ ...emotions, enabled: false, status: "off", setup_progress: null }, topics, email],
    }),
    "PATCH /api/admin/features/emotions": () => {
      turnedOn = true;
      return {
        status: 503,
        body: { code: "queue_unavailable", message: "The job queue is unavailable." },
      };
    },
  });

  await userEvent.click(
    within(await rowOf("Emotions and sentiment")).getByRole("button", { name: "Turn on" }),
  );

  expect(
    await screen.findByText(/Emotions and sentiment is on, but its setup couldn't start/),
  ).toBeTruthy();
  const row = within(await rowOf("Emotions and sentiment"));
  expect(await row.findByText("The setup failed: The job queue is unavailable.")).toBeTruthy();
  expect(row.getByRole("button", { name: "Run setup" })).toBeTruthy();
  expect(screen.queryByText(/wasn't turned on/)).toBeNull();
});

test("a list that fails to load offers Try again", async () => {
  renderPage({ "GET /api/admin/features": { status: 500, body: {} } });

  expect(await screen.findByText(/The features didn't load/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});
