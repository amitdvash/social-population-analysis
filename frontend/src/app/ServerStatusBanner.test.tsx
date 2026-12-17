import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen } from "@testing-library/react";
import { onlineManager, useQuery } from "@tanstack/react-query";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { ApiError, NetworkError } from "../api/client";
import { theme } from "../design-system/theme";
import { TestQueryProvider } from "../test/TestQueryProvider";
import { ServerStatusBanner } from "./ServerStatusBanner";

function Page({ load }: { load: () => Promise<string> }) {
  const query = useQuery({ queryKey: ["page"], queryFn: load });
  return <p>{query.data ?? query.status}</p>;
}

function renderWith(load: () => Promise<string>) {
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <ServerStatusBanner />
        <Page load={load} />
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const unreachable = "Can't reach the server. Check your connection, or try again in a minute.";
const noAnswer = () => Promise.reject(new NetworkError(new TypeError("Failed to fetch")));

afterEach(() => onlineManager.setOnline(true));

test("shows the bar when a request gets no answer, and Try again hides it once one does", async () => {
  const load = vi.fn<() => Promise<string>>(noAnswer);
  renderWith(load);

  expect((await screen.findByRole("alert")).textContent).toContain(unreachable);

  load.mockResolvedValue("3 datasets");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await screen.findByText("3 datasets")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("shows the bar when nginx answers 502 because the API is down", async () => {
  renderWith(() =>
    Promise.reject(new ApiError(502, { code: "http_error", message: "Bad gateway" })),
  );

  expect((await screen.findByRole("alert")).textContent).toContain(unreachable);
});

test("an error answer from the API itself doesn't show the bar: the server is reachable", async () => {
  renderWith(() =>
    Promise.reject(new ApiError(500, { code: "internal_error", message: "Internal error." })),
  );

  expect(await screen.findByText("error")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("says the user is offline while the browser has no connection", async () => {
  renderWith(() => Promise.resolve("3 datasets"));
  expect(await screen.findByText("3 datasets")).toBeTruthy();

  act(() => onlineManager.setOnline(false));

  expect(screen.getByRole("alert").textContent).toBe(
    "You're offline. The page will update when your connection is back.",
  );
  act(() => onlineManager.setOnline(true));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a bug in the page's own code doesn't blame the server", async () => {
  renderWith(() => Promise.reject(new TypeError("Cannot read properties of undefined")));

  expect(await screen.findByText("error")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});
