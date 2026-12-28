import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import { delayPosts, fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { aResumeOption } from "../../../shared/resumeTestData";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { Run } from "../api";
import { RunsPage } from "./RunsPage";

const running: Run = {
  id: 14,
  project_id: 1,
  type: "questionnaire",
  title: "PHQ-9 · covid_tweets",
  params: {},
  status: "running",
  progress: { done: 12, total: 40 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-05T09:00:00Z",
  queued_at: "2026-12-05T09:00:00Z",
  started_at: "2026-12-05T09:12:00Z",
  finished_at: null,
};
const failed: Run = {
  ...running,
  id: 12,
  type: "emotion_analysis",
  title: "Emotions · covid_tweets",
  status: "failed",
  progress: { done: 34, total: 103 },
  error: { code: "internal_error", message: "The job failed unexpectedly." },
};
const interrupted: Run = {
  ...failed,
  id: 11,
  type: "topic_modeling",
  title: "Topic modeling",
  status: "interrupted",
};
const cancelled: Run = {
  ...failed,
  id: 10,
  type: "emotions",
  title: "Emotions",
  status: "cancelled",
  error: null,
};
const succeeded: Run = {
  ...running,
  id: 9,
  type: "topics",
  title: "Topics",
  status: "succeeded",
  progress: { done: 5, total: 5 },
};
const waiting: Run = {
  ...running,
  id: 15,
  status: "queued",
  progress: { done: 0, total: null },
  queued_at: new Date().toISOString(),
  started_at: null,
};
const stuck: Run = {
  ...waiting,
  id: 16,
  queued_at: new Date(Date.now() - 2 * 3600_000).toISOString(),
};

const runsPage = (items: Run[]) => ({
  status: 200,
  body: { items, total: items.length, page: 1, page_size: 100 },
});

function OpenedRun() {
  return <h1>Run {useParams().runId}</h1>;
}

function renderPage(routes: FakeRoutes) {
  const requests = fakeApi(routes);
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/runs"]}>
          <Routes>
            <Route path="projects/:projectId/runs" element={<RunsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<OpenedRun />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  return requests;
}

const rowOf = async (name: string) =>
  (await screen.findByTitle(name)).closest("[role=row]") as HTMLElement;

afterEach(() => vi.useRealTimers());

test("shows each run's title, status, progress and starter, with Resume only where it applies", async () => {
  renderPage({
    "GET /api/projects/1/jobs": runsPage([
      running,
      failed,
      interrupted,
      cancelled,
      succeeded,
      waiting,
    ]),
  });

  const runningRow = await rowOf("PHQ-9 · covid_tweets · run #14");
  expect(within(runningRow).getByText("PHQ-9 · covid_tweets")).toBeTruthy();
  expect(within(runningRow).getByText("run #14")).toBeTruthy();
  expect(within(runningRow).getByText("Running")).toBeTruthy();
  expect(within(runningRow).getByText("12 / 40 batches")).toBeTruthy();
  expect(within(runningRow).getByRole("progressbar").getAttribute("aria-valuenow")).toBe("30");
  expect(within(runningRow).getByText("Noa Tal")).toBeTruthy();
  expect(within(runningRow).getByRole("button", { name: "Cancel" })).toBeTruthy();
  expect(within(runningRow).queryByRole("button", { name: "Resume" })).toBeNull();

  const failedRow = await rowOf("Emotions · covid_tweets · run #12");
  expect(within(failedRow).getByText("Failed")).toBeTruthy();
  expect(within(failedRow).getByRole("button", { name: "Resume" })).toBeTruthy();
  expect(within(failedRow).queryByRole("button", { name: "Cancel" })).toBeNull();

  const interruptedRow = await rowOf("Topic modeling · run #11");
  expect(within(interruptedRow).getByText("Interrupted")).toBeTruthy();
  expect(within(interruptedRow).getByRole("button", { name: "Resume" })).toBeTruthy();

  const cancelledRow = await rowOf("Emotions · run #10");
  expect(within(cancelledRow).getByText("Cancelled")).toBeTruthy();
  expect(within(cancelledRow).queryByRole("button")).toBeNull();

  const succeededRow = await rowOf("Topics · run #9");
  expect(within(succeededRow).getByText("Done")).toBeTruthy();
  expect(within(succeededRow).getByRole("progressbar").getAttribute("aria-valuenow")).toBe("100");
  expect(within(succeededRow).queryByRole("button")).toBeNull();

  const queuedRow = await rowOf("PHQ-9 · covid_tweets · run #15");
  expect(within(queuedRow).getByText("Queued")).toBeTruthy();
  expect(within(queuedRow).getByText("0 batches")).toBeTruthy();
  expect(within(queuedRow).getByRole("progressbar").getAttribute("aria-valuenow")).toBe("0");
  expect(within(queuedRow).getByRole("button", { name: "Cancel" })).toBeTruthy();
  expect(within(queuedRow).queryByRole("button", { name: "Resume" })).toBeNull();
});

test("a run that has waited in the queue for over an hour can be resumed", async () => {
  renderPage({ "GET /api/projects/1/jobs": runsPage([stuck]) });

  const row = await rowOf("PHQ-9 · covid_tweets · run #16");
  expect(within(row).getByRole("button", { name: "Resume" })).toBeTruthy();
  expect(within(row).getByRole("button", { name: "Cancel" })).toBeTruthy();
});

test("Stop shows on a queued or running run, and a stopped run offers only Resume", async () => {
  const stopped: Run = { ...failed, id: 17, status: "stopped", error: null };
  renderPage({ "GET /api/projects/1/jobs": runsPage([running, waiting, stopped]) });

  for (const name of ["PHQ-9 · covid_tweets · run #14", "PHQ-9 · covid_tweets · run #15"]) {
    const row = await rowOf(name);
    expect(within(row).getByRole("button", { name: "Stop" })).toBeTruthy();
    expect(within(row).getByRole("button", { name: "Cancel" })).toBeTruthy();
  }
  const stoppedRow = await rowOf("Emotions · covid_tweets · run #17");
  expect(within(stoppedRow).getByText("Stopped")).toBeTruthy();
  expect(within(stoppedRow).getByRole("button", { name: "Resume" })).toBeTruthy();
  expect(within(stoppedRow).queryByRole("button", { name: "Stop" })).toBeNull();
  expect(within(stoppedRow).queryByRole("button", { name: "Cancel" })).toBeNull();
});

test("Stop stops a run without opening it or asking, then shows it stopped", async () => {
  let isStopped = false;
  const requests = renderPage({
    "GET /api/projects/1/jobs": () =>
      runsPage([isStopped ? { ...running, status: "stopped" } : running]),
    "POST /api/projects/1/jobs/14/stop": () => {
      isStopped = true;
      return { status: 200, body: { ...running, status: "stopped" } };
    },
  });

  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Stop" }),
  );

  expect(await screen.findByText("Stopped")).toBeTruthy();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
  expect(screen.queryByRole("heading", { name: "Run 14" })).toBeNull();
});

test("when Stop is refused, shows the backend's message", async () => {
  renderPage({
    "GET /api/projects/1/jobs": runsPage([running]),
    "POST /api/projects/1/jobs/14/stop": {
      status: 409,
      body: { code: "job_not_stoppable", message: "Only a queued or running job can be stopped." },
    },
  });

  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Stop" }),
  );

  expect(await screen.findByText("Only a queued or running job can be stopped.")).toBeTruthy();
});

test("asks for every page of runs", async () => {
  const second = { ...running, id: 1 };
  const requests = renderPage({
    "GET /api/projects/1/jobs": (request) => {
      const page = Number(new URL(request.url).searchParams.get("page"));
      return {
        status: 200,
        body: { items: page === 1 ? [running] : [second], total: 2, page, page_size: 1 },
      };
    },
  });

  await rowOf("PHQ-9 · covid_tweets · run #1");
  expect(requests).toHaveLength(2);
});

test("a run that moved onto the next page between two requests is listed once", async () => {
  const second = { ...running, id: 1 };
  renderPage({
    "GET /api/projects/1/jobs": (request) => {
      const page = Number(new URL(request.url).searchParams.get("page"));
      return {
        status: 200,
        body: { items: page === 1 ? [running] : [running, second], total: 2, page, page_size: 1 },
      };
    },
  });

  await rowOf("PHQ-9 · covid_tweets · run #1");
  expect(screen.getAllByTitle("PHQ-9 · covid_tweets · run #14")).toHaveLength(1);
});

test("with no runs, says so", async () => {
  renderPage({ "GET /api/projects/1/jobs": runsPage([]) });

  expect(await screen.findByText("No runs yet")).toBeTruthy();
});

test("when the runs don't load, says so and loads them again on retry", async () => {
  let fails = true;
  renderPage({
    "GET /api/projects/1/jobs": () =>
      fails
        ? { status: 500, body: { code: "internal_error", message: "Internal error." } }
        : runsPage([succeeded]),
  });
  expect(await screen.findByText(/The runs didn't load/)).toBeTruthy();

  fails = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await rowOf("Topics · run #9")).toBeTruthy();
});

test("Resume continues a failed run without opening it, then shows the run's new status", async () => {
  let isResumed = false;
  const requests = renderPage({
    "GET /api/projects/1/jobs": () =>
      runsPage(isResumed ? [{ ...failed, status: "queued" }] : [failed]),
    "GET /api/projects/1/jobs/12/resume-options": { status: 200, body: [] },
    "POST /api/projects/1/jobs/12/resume": () => {
      isResumed = true;
      return { status: 200, body: { ...failed, status: "queued" } };
    },
  });

  await userEvent.click(
    within(await rowOf("Emotions · covid_tweets · run #12")).getByRole("button", {
      name: "Resume",
    }),
  );

  expect(await screen.findByText("Queued")).toBeTruthy();
  expect(requests.some((request) => request.method === "POST")).toBe(true);
  expect(screen.queryByRole("heading", { name: "Run 12" })).toBeNull();
});

test("a double click on Resume sends one request", async () => {
  const requests = renderPage({
    "GET /api/projects/1/jobs": runsPage([failed]),
    "GET /api/projects/1/jobs/12/resume-options": { status: 200, body: [] },
    "POST /api/projects/1/jobs/12/resume": { status: 200, body: { ...failed, status: "queued" } },
  });

  delayPosts(100);
  const button = within(await rowOf("Emotions · covid_tweets · run #12")).getByRole("button", {
    name: "Resume",
  });
  await userEvent.dblClick(button);

  await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
});

test("when Resume is refused, shows the backend's message", async () => {
  renderPage({
    "GET /api/projects/1/jobs": runsPage([failed]),
    "GET /api/projects/1/jobs/12/resume-options": { status: 200, body: [] },
    "POST /api/projects/1/jobs/12/resume": {
      status: 409,
      body: {
        code: "active_job_limit_reached",
        message:
          "You already have 2 jobs queued or running. Start another when one of them finishes.",
      },
    },
  });

  await userEvent.click(
    within(await rowOf("Emotions · covid_tweets · run #12")).getByRole("button", {
      name: "Resume",
    }),
  );

  expect(await screen.findByText(/You already have 2 jobs queued or running/)).toBeTruthy();
});

test("Resume on the list asks for the provider when the run uses the user's own account", async () => {
  const requests = renderPage({
    "GET /api/projects/1/jobs": runsPage([failed]),
    "GET /api/projects/1/jobs/12/resume-options": {
      status: 200,
      body: [aResumeOption({ is_current: true })],
    },
  });

  await userEvent.click(
    within(await rowOf("Emotions · covid_tweets · run #12")).getByRole("button", {
      name: "Resume",
    }),
  );

  expect(
    await screen.findByRole("dialog", { name: "Resume Emotions · covid_tweets · run #12?" }),
  ).toBeTruthy();
  expect(requests.some((request) => request.method === "POST")).toBe(false);
});

const cancelEndpoint = "POST /api/projects/1/jobs/14/cancel";
const dialog = () =>
  screen.findByRole("dialog", { name: "Cancel PHQ-9 · covid_tweets · run #14?" });

test("Cancel asks first, then stops the run without opening it and shows it as cancelled", async () => {
  let isCancelled = false;
  const requests = renderPage({
    "GET /api/projects/1/jobs": () =>
      runsPage([isCancelled ? { ...running, status: "cancelled" } : running]),
    [cancelEndpoint]: () => {
      isCancelled = true;
      return { status: 200, body: { ...running, status: "cancelled" } };
    },
  });

  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );
  const asking = await dialog();
  expect(within(asking).getByText(/stops after the batch it is working on/)).toBeTruthy();
  expect(within(asking).getByText(/cannot be resumed/)).toBeTruthy();
  expect(requests.some((request) => request.method === "POST")).toBe(false);

  await userEvent.click(within(asking).getByRole("button", { name: "Cancel run" }));

  expect(await screen.findByText("Cancelled")).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
  expect(screen.queryByRole("heading", { name: "Run 14" })).toBeNull();
});

test("the dialog for a queued run says it will never start", async () => {
  renderPage({ "GET /api/projects/1/jobs": runsPage([{ ...waiting, id: 14 }]) });

  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );

  expect(within(await dialog()).getByText(/will never start/)).toBeTruthy();
});

test("Keep run closes the dialog and sends nothing", async () => {
  const requests = renderPage({ "GET /api/projects/1/jobs": runsPage([running]) });

  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );
  await userEvent.click(within(await dialog()).getByRole("button", { name: "Keep run" }));

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(requests.some((request) => request.method === "POST")).toBe(false);
});

test("a double click on Cancel run sends one request", async () => {
  const requests = renderPage({
    "GET /api/projects/1/jobs": runsPage([running]),
    [cancelEndpoint]: { status: 200, body: { ...running, status: "cancelled" } },
  });

  delayPosts(100);
  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );
  const confirm = within(await dialog()).getByRole("button", { name: "Cancel run" });
  await userEvent.dblClick(confirm);

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
});

test("when Cancel is refused, shows the backend's message", async () => {
  renderPage({
    "GET /api/projects/1/jobs": runsPage([running]),
    [cancelEndpoint]: {
      status: 409,
      body: {
        code: "job_not_cancellable",
        message: "Only a queued or running job can be cancelled.",
      },
    },
  });

  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );
  await userEvent.click(within(await dialog()).getByRole("button", { name: "Cancel run" }));

  expect(await screen.findByText("Only a queued or running job can be cancelled.")).toBeTruthy();
});

test("the open dialog follows the run: queued wording becomes running wording when it starts", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let runs: Run[] = [{ ...waiting, id: 14 }];
  renderPage({ "GET /api/projects/1/jobs": () => runsPage(runs) });
  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );
  expect(within(await dialog()).getByText(/will never start/)).toBeTruthy();

  runs = [running];
  await act(() => vi.advanceTimersByTimeAsync(5000));

  const asking = await dialog();
  expect(within(asking).getByText(/stops after the batch it is working on/)).toBeTruthy();
  expect(within(asking).queryByText(/will never start/)).toBeNull();
});

test("the dialog closes when the run finishes while it is open", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let runs: Run[] = [running];
  renderPage({ "GET /api/projects/1/jobs": () => runsPage(runs) });
  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );
  await dialog();

  runs = [{ ...running, status: "succeeded", progress: { done: 40, total: 40 } }];
  await act(() => vi.advanceTimersByTimeAsync(5000));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("when Cancel fails without an answer from the API, says to check the connection", async () => {
  renderPage({
    "GET /api/projects/1/jobs": runsPage([running]),
    [cancelEndpoint]: { status: 502, body: "Bad Gateway" },
  });

  await userEvent.click(
    within(await rowOf("PHQ-9 · covid_tweets · run #14")).getByRole("button", { name: "Cancel" }),
  );
  await userEvent.click(within(await dialog()).getByRole("button", { name: "Cancel run" }));

  expect(
    await screen.findByText("Something went wrong. Check your connection and try again."),
  ).toBeTruthy();
});

test("clicking a run opens its page", async () => {
  renderPage({ "GET /api/projects/1/jobs": runsPage([succeeded]) });

  await userEvent.click(await screen.findByTitle("Topics · run #9"));

  expect(screen.getByRole("heading", { name: "Run 9" })).toBeTruthy();
});

test("refreshes every 5 seconds while a run is active, and stops when none is", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let runs = [running];
  const requests = renderPage({ "GET /api/projects/1/jobs": () => runsPage(runs) });
  await rowOf("PHQ-9 · covid_tweets · run #14");
  expect(requests).toHaveLength(1);

  runs = [{ ...running, progress: { done: 20, total: 40 } }];
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByText("20 / 40 batches")).toBeTruthy();
  expect(requests).toHaveLength(2);

  runs = [{ ...running, status: "succeeded", progress: { done: 40, total: 40 } }];
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByText("Done")).toBeTruthy();
  expect(requests).toHaveLength(3);

  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(requests).toHaveLength(3);
});
