import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import { delayPosts, fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { ToastProvider } from "../../../design-system";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { DatasetOut } from "../../../shared/datasets";
import { aResumeOption } from "../../../shared/resumeTestData";
import type { RunDetail } from "../../../shared/runs";
import { RunDetailPage } from "./RunDetailPage";
import { RunsPage } from "./RunsPage";

const NOW = new Date("2026-12-05T11:00:00Z");

const firstAttempt: RunDetail["attempts"][number] = {
  attempt: 1,
  queued_at: "2026-12-05T09:00:00Z",
  started_at: "2026-12-05T10:00:00Z",
  ended_at: null,
  outcome: null,
  provider_label: null,
  batches_at_start: 0,
  processing_seconds: 3600,
  running_seconds: 3600,
};

const run: RunDetail = {
  id: 14,
  project_id: 1,
  type: "questionnaire",
  title: "PHQ-9 · covid_tweets",
  params: { dataset_id: 7, questionnaire: "PHQ-9", posts_per_author: 20, sample: { seed: 42 } },
  status: "running",
  progress: { done: 10, total: 40 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-05T09:00:00Z",
  queued_at: "2026-12-05T09:00:00Z",
  started_at: "2026-12-05T10:00:00Z",
  finished_at: null,
  attempts: [firstAttempt],
  running_seconds: 3600,
  can_delete: false,
  own_parameters: null,
};

// Stopped after an hour with 10 batches done and resumed the next day. It has been running for
// 30 minutes, the first 18 of them skipping the saved batches.
const resumedRun: RunDetail = {
  ...run,
  attempt: 2,
  started_at: "2026-12-04T10:00:00Z",
  attempts: [
    {
      ...firstAttempt,
      started_at: "2026-12-04T10:00:00Z",
      ended_at: "2026-12-04T11:00:00Z",
      outcome: "stopped",
    },
    {
      ...firstAttempt,
      attempt: 2,
      started_at: "2026-12-05T10:30:00Z",
      batches_at_start: 10,
      processing_seconds: 720,
      running_seconds: 1800,
    },
  ],
  running_seconds: 5400,
};

const historyOf = (card: HTMLElement) =>
  within(card)
    .queryAllByRole("definition")
    .map((event) => [event.previousElementSibling?.textContent, event.textContent]);

async function findRows(card: string) {
  const title = await screen.findByRole("heading", { level: 2, name: card });
  return historyOf(title.closest("section") as HTMLElement);
}

/** The browser's Back button. */
function Back() {
  const navigate = useNavigate();
  return <button onClick={() => void navigate(-1)}>Back</button>;
}

const findHistory = () => findRows("History");

const tweets: DatasetOut = {
  id: 7,
  project_id: 1,
  name: "tweets_data",
  uploaded_by: { user_id: 1, full_name: "Noa Tal" },
  created_at: "2026-12-01T10:00:00Z",
  report: {
    authors_read: 40,
    authors_kept: 40,
    posts_read: 3200,
    posts_kept: 3200,
    rejected_authors: {},
    rejected_posts: {},
    population_counts: null,
    authors_without_population: null,
  },
};

const datasetsEndpoint = "GET /api/projects/1/datasets";

const datasetsAnswer = (items: DatasetOut[]) => ({
  [datasetsEndpoint]: { status: 200, body: { items, total: items.length } },
});

/** `holdDatasets` leaves the datasets request without an answer. */
function renderPage(
  routes: FakeRoutes,
  { holdDatasets = false, history = ["/projects/1/runs/14"] } = {},
) {
  const requests = fakeApi({ ...datasetsAnswer([tweets]), ...routes });
  if (holdDatasets) {
    const reply = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) =>
      (input as Request).url.includes("/datasets")
        ? new Promise<Response>(() => undefined)
        : reply(input, init),
    );
  }
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <ToastProvider>
          <MemoryRouter initialEntries={history}>
            <Back />
            <Routes>
              <Route path="projects/:projectId/runs" element={<RunsPage />} />
              <Route path="projects/:projectId/runs/:runId" element={<RunDetailPage />} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  return requests;
}

const answer = (body: RunDetail) => ({ "GET /api/projects/1/jobs/14": { status: 200, body } });

// A run with nothing to choose, e.g. of emotions, resumes at once.
const noOptions = {
  "GET /api/projects/1/jobs/14/resume-options": { status: 200, body: [] },
} satisfies FakeRoutes;

const groq = aResumeOption({ is_current: true });
const openRouter = aResumeOption({
  provider: "openrouter",
  provider_label: "OpenRouter",
  price: "paid",
});

afterEach(() => vi.useRealTimers());

test("shows the run's title, progress, time and parameters, with a way back to Runs", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: NOW });
  renderPage(answer(run));

  expect(
    await screen.findByRole("heading", { level: 1, name: "PHQ-9 · covid_tweets · run #14" }),
  ).toBeTruthy();
  expect(screen.getByText(/started today at \d\d:\d\d by Noa Tal/)).toBeTruthy();
  expect(screen.getByText("25%")).toBeTruthy();
  expect(screen.getByText("10 / 40")).toBeTruthy();
  expect(screen.getByText("Batch 11 is running")).toBeTruthy();
  expect(screen.getByRole("progressbar", { name: "Batches finished" })).toBeTruthy();
  expect(screen.getByText("1 h 0 min")).toBeTruthy();
  // 10 batches in 60 minutes, 30 left: 3 hours.
  expect(screen.getByText("About 3 h 0 min left")).toBeTruthy();
  expect(screen.getByText("Questionnaire", { selector: "dt" })).toBeTruthy();
  expect(screen.getByText("PHQ-9", { selector: "dd" })).toBeTruthy();
  expect(screen.getByText("Posts per author", { selector: "dt" })).toBeTruthy();
  expect(screen.getByText("20", { selector: "dd" })).toBeTruthy();
  expect(screen.getByText('{"seed":42}', { selector: "dd" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Runs" }).getAttribute("href")).toBe("/projects/1/runs");
  expect(screen.queryByRole("button", { name: "Resume run" })).toBeNull();
  expect(screen.getByRole("button", { name: "Cancel run" })).toBeTruthy();
});

test.each(["succeeded", "failed", "interrupted", "cancelled", "stopped"] as const)(
  "a %s run has no Cancel or Stop button",
  async (status) => {
    renderPage(answer({ ...run, status }));

    await screen.findByRole("heading", { level: 1, name: "PHQ-9 · covid_tweets · run #14" });
    expect(screen.queryByRole("button", { name: "Cancel run" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Stop run" })).toBeNull();
  },
);

test("a queued run can be cancelled", async () => {
  renderPage(answer({ ...run, status: "queued", started_at: null }));

  expect(await screen.findByRole("button", { name: "Cancel run" })).toBeTruthy();
});

test("a resumed run shows its total time, first start and the time left at its current rate", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: NOW });
  renderPage(answer({ ...resumedRun, progress: { done: 16, total: 40 } }));

  expect(await screen.findByText("1 h 30 min")).toBeTruthy();
  expect(screen.getByText(/started yesterday by Noa Tal/)).toBeTruthy();
  // 6 batches in the 12 minutes since its first new one began, 24 left: 48 minutes.
  expect(screen.getByText("About 48 min left")).toBeTruthy();
});

test.each([
  ["has not finished a new batch", { ...resumedRun, progress: { done: 10, total: 40 } }],
  [
    "is still skipping saved batches, or started before this was recorded",
    {
      ...resumedRun,
      progress: { done: 16, total: 40 },
      attempts: [{ ...firstAttempt, attempt: 2, batches_at_start: null, processing_seconds: null }],
    },
  ],
])("no time estimate while the resumed attempt %s", async (_, resumed) => {
  renderPage(answer(resumed));

  expect(await screen.findByText("1 h 30 min")).toBeTruthy();
  expect(screen.queryByText(/ left$/)).toBeNull();
});

test("the history lists every start, end and resume in order, with its date and time", async () => {
  renderPage(
    answer({
      ...resumedRun,
      status: "succeeded",
      attempts: [
        { ...firstAttempt, ended_at: "2026-12-05T10:00:30Z", outcome: "interrupted" },
        {
          ...firstAttempt,
          attempt: 2,
          started_at: "2026-12-05T10:00:40Z",
          ended_at: "2026-12-06T12:00:00Z",
          outcome: "succeeded",
        },
      ],
    }),
  );

  // The tests run in America/New_York.
  expect(await findHistory()).toEqual([
    ["5 Dec 2026, 05:00", "Started"],
    ["5 Dec 2026, 05:00", "Interrupted"],
    ["5 Dec 2026, 05:00", "Resumed"],
    ["6 Dec 2026, 07:00", "Finished"],
  ]);
});

test.each([
  ["interrupted", "Did not start"],
  ["cancelled", "Cancelled"],
  ["failed", "Failed"],
] as const)("the history of an attempt that ended %s in the queue", async (outcome, event) => {
  renderPage(
    answer({
      ...run,
      attempts: [{ ...firstAttempt, started_at: null, ended_at: "2026-12-05T10:00:00Z", outcome }],
    }),
  );

  expect(await findHistory()).toEqual([["5 Dec 2026, 05:00", event]]);
});

test("a run queued for over an hour can be resumed", async () => {
  renderPage(
    answer({
      ...run,
      status: "queued",
      started_at: null,
      queued_at: new Date(Date.now() - 2 * 3600_000).toISOString(),
    }),
  );

  expect(await screen.findByRole("button", { name: "Resume run" })).toBeTruthy();
});

test("a double click on Resume sends one request, and a refused one reloads the run", async () => {
  let gets = 0;
  const requests = renderPage({
    "GET /api/projects/1/jobs/14": () => {
      gets += 1;
      return { status: 200, body: { ...run, status: "failed" } };
    },
    ...noOptions,
    "POST /api/projects/1/jobs/14/resume": {
      status: 503,
      body: { code: "queue_unavailable", message: "The job queue is unavailable." },
    },
  });

  delayPosts(100);
  await userEvent.dblClick(await screen.findByRole("button", { name: "Resume run" }));

  expect(await screen.findByText("The job queue is unavailable.")).toBeTruthy();
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
  expect(gets).toBe(2);
});

test("a queued run has no time estimate, and a run with no finished batch has none either", async () => {
  renderPage(
    answer({
      ...run,
      status: "queued",
      started_at: null,
      progress: { done: 0, total: null },
      attempts: [
        {
          ...firstAttempt,
          started_at: null,
          batches_at_start: null,
          processing_seconds: null,
          running_seconds: 0,
        },
      ],
      running_seconds: 0,
    }),
  );

  expect(await screen.findByText("Not started")).toBeTruthy();
  expect(screen.getByText("0%")).toBeTruthy();
  expect(screen.getByText("Nothing recorded yet.")).toBeTruthy();
  expect(screen.queryByText(/left/)).toBeNull();
});

test("a failed run shows the error and can be resumed", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: NOW });
  renderPage(
    answer({
      ...run,
      status: "failed",
      finished_at: "2026-12-05T10:30:00Z",
      running_seconds: 1800,
      error: { code: "provider_down", message: "The model provider did not answer." },
    }),
  );

  expect(await screen.findByText(/The model provider did not answer\./)).toBeTruthy();
  expect(screen.getByText("Failed")).toBeTruthy();
  expect(screen.getByText("30 min")).toBeTruthy();
  expect(screen.queryByText(/left/)).toBeNull();
  expect(screen.getByRole("button", { name: "Resume run" })).toBeTruthy();
});

test("a failed run says when to resume it in the user's own time", async () => {
  const message = "Your account reached its limit. Resume the run after 28 Dec 2026, 20:26 UTC.";
  renderPage(answer({ ...run, status: "failed", error: { code: "llm_quota_used_up", message } }));

  // The tests run in New York.
  expect(await screen.findByText(/Resume the run after 28 Dec 2026, 15:26\./)).toBeTruthy();
  expect(screen.queryByText(/UTC/)).toBeNull();
});

test("an interrupted run is labelled Interrupted and can be resumed", async () => {
  renderPage(answer({ ...run, status: "interrupted", error: null }));

  expect(await screen.findAllByText("Interrupted")).not.toHaveLength(0);
  expect(screen.getByText(/The server stopped this run before it finished/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Resume run" })).toBeTruthy();
});

test("Resume sends the request and shows the run as queued", async () => {
  let isResumed = false;
  const requests = renderPage({
    "GET /api/projects/1/jobs/14": () => ({
      status: 200,
      body: isResumed ? { ...run, status: "queued" } : { ...run, status: "failed" },
    }),
    ...noOptions,
    "POST /api/projects/1/jobs/14/resume": () => {
      isResumed = true;
      return { status: 200, body: { ...run, status: "queued" } };
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Resume run" }));

  expect(await screen.findByText("Queued")).toBeTruthy();
  expect(requests.some((request) => request.method === "POST")).toBe(true);
});

test.each([
  ["job_not_resumable", 409, "Only an interrupted or failed job can be resumed."],
  ["queue_unavailable", 503, "The job queue is unavailable. Try again in a few minutes."],
])("when Resume fails with %s, shows the backend's message", async (code, status, message) => {
  renderPage({
    ...answer({ ...run, status: "failed" }),
    ...noOptions,
    "POST /api/projects/1/jobs/14/resume": { status, body: { code, message } },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Resume run" }));

  expect(await screen.findByText(message)).toBeTruthy();
});

test("a run that stopped by itself says why and how much it finished", async () => {
  const message = "Your Groq account reached its usage limit.";
  renderPage(answer({ ...run, status: "stopped", error: { code: "llm_quota_used_up", message } }));

  expect(
    await screen.findByText(
      `${message} Finished so far: 10 / 40 batches. Resume continues after them.`,
    ),
  ).toBeTruthy();
  expect(screen.queryByText(/It saves the batch it was on first/)).toBeNull();
});

test("a run that stopped by itself before its first batch says that nothing was finished", async () => {
  const message = "This model needs your own Groq API key.";
  renderPage(
    answer({
      ...run,
      status: "stopped",
      progress: { done: 0, total: null },
      error: { code: "llm_key_missing", message },
    }),
  );

  expect(await screen.findByText(`${message} No batch was finished yet.`)).toBeTruthy();
});

test("the history says which provider each attempt asked", async () => {
  const [first, second] = resumedRun.attempts;
  renderPage(
    answer({
      ...resumedRun,
      attempts: [
        { ...first, provider_label: "OpenRouter" },
        { ...second, provider_label: "Groq" },
      ],
    }),
  );

  expect((await findHistory()).map(([, event]) => event)).toEqual([
    "Started on OpenRouter",
    "Stopped",
    "Resumed on Groq",
  ]);
});

test("Resume of a run on an outside provider asks first, then sends the choice", async () => {
  const requests = renderPage({
    ...answer({ ...run, status: "stopped" }),
    "GET /api/projects/1/jobs/14/resume-options": { status: 200, body: [groq, openRouter] },
    "POST /api/projects/1/jobs/14/resume": { status: 200, body: { ...run, status: "queued" } },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Resume run" }));
  const dialog = await screen.findByRole("dialog");
  expect(requests.some((request) => request.method === "POST")).toBe(false);
  await userEvent.click(within(dialog).getByRole("combobox", { name: "Provider" }));
  await userEvent.click(screen.getByRole("option", { name: "OpenRouter · paid" }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Resume run" }));

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const [post] = requests.filter((request) => request.method === "POST");
  expect(await post.clone().json()).toEqual({
    provider: "openrouter",
    model: "openai/gpt-oss-20b",
  });
});

test("Stop run stops the run at once, and a stopped run can be resumed", async () => {
  let isStopped = false;
  const requests = renderPage({
    "GET /api/projects/1/jobs/14": () => ({
      status: 200,
      body: isStopped ? { ...run, status: "stopped" } : run,
    }),
    "POST /api/projects/1/jobs/14/stop": () => {
      isStopped = true;
      return { status: 200, body: { ...run, status: "stopped" } };
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Stop run" }));

  expect(await screen.findAllByText("Stopped")).not.toHaveLength(0);
  expect(screen.getByText(/This run was stopped. It saves the batch it was on first/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Resume run" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Stop run" })).toBeNull();
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
});

test("when Stop fails, shows the backend's message", async () => {
  const message = "Only a queued or running job can be stopped.";
  renderPage({
    ...answer(run),
    "POST /api/projects/1/jobs/14/stop": {
      status: 409,
      body: { code: "job_not_stoppable", message },
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Stop run" }));

  expect(await screen.findByText(message)).toBeTruthy();
});

const cancelEndpoint = "POST /api/projects/1/jobs/14/cancel";

test("Cancel run asks first, then stops the run and shows it as cancelled", async () => {
  let isCancelled = false;
  const requests = renderPage({
    "GET /api/projects/1/jobs/14": () => ({
      status: 200,
      body: isCancelled ? { ...run, status: "cancelled" } : run,
    }),
    [cancelEndpoint]: () => {
      isCancelled = true;
      return { status: 200, body: { ...run, status: "cancelled" } };
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Cancel run" }));
  const asking = await screen.findByRole("dialog", {
    name: "Cancel PHQ-9 · covid_tweets · run #14?",
  });
  expect(within(asking).getByText(/Batches that already finished stay saved/)).toBeTruthy();
  expect(requests.some((request) => request.method === "POST")).toBe(false);

  await userEvent.click(within(asking).getByRole("button", { name: "Cancel run" }));

  expect(await screen.findByText("Cancelled")).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.queryByRole("button", { name: "Cancel run" })).toBeNull();
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
});

test("Keep run closes the dialog and sends nothing", async () => {
  const requests = renderPage(answer(run));

  await userEvent.click(await screen.findByRole("button", { name: "Cancel run" }));
  await userEvent.click(await screen.findByRole("button", { name: "Keep run" }));

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(requests.some((request) => request.method === "POST")).toBe(false);
});

test("a double click on Cancel run in the dialog sends one request", async () => {
  const requests = renderPage({
    ...answer(run),
    [cancelEndpoint]: { status: 200, body: { ...run, status: "cancelled" } },
  });

  delayPosts(100);
  await userEvent.click(await screen.findByRole("button", { name: "Cancel run" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.dblClick(within(dialog).getByRole("button", { name: "Cancel run" }));

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(1);
});

test("when Cancel is refused, shows the backend's message and reloads the run", async () => {
  let isFinished = false;
  renderPage({
    "GET /api/projects/1/jobs/14": () => ({
      status: 200,
      body: isFinished ? { ...run, status: "succeeded" } : run,
    }),
    [cancelEndpoint]: () => {
      isFinished = true;
      return {
        status: 409,
        body: {
          code: "job_not_cancellable",
          message: "Only a queued or running job can be cancelled.",
        },
      };
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Cancel run" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Cancel run" }));

  expect(await screen.findByText("Only a queued or running job can be cancelled.")).toBeTruthy();
  expect(await screen.findByText("Done")).toBeTruthy();
});

test("the dialog closes when the run finishes while it is open", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: NOW });
  let current = run;
  renderPage({ "GET /api/projects/1/jobs/14": () => ({ status: 200, body: current }) });
  await userEvent.click(await screen.findByRole("button", { name: "Cancel run" }));
  await screen.findByRole("dialog");

  current = { ...run, status: "succeeded", progress: { done: 40, total: 40 } };
  await act(() => vi.advanceTimersByTimeAsync(5000));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.queryByRole("button", { name: "Cancel run" })).toBeNull();
});

test("when Cancel fails without an answer from the API, says to check the connection", async () => {
  renderPage({
    ...answer(run),
    [cancelEndpoint]: { status: 502, body: "Bad Gateway" },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Cancel run" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Cancel run" }));

  expect(
    await screen.findByText("Something went wrong. Check your connection and try again."),
  ).toBeTruthy();
});

test("a run that doesn't exist shows the error state", async () => {
  renderPage({
    "GET /api/projects/1/jobs/14": {
      status: 404,
      body: { code: "job_not_found", message: "Job not found." },
    },
  });

  expect(await screen.findByText(/The run didn't load/)).toBeTruthy();
});

test("refreshes every 5 seconds while the run is active, and stops when it ends", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: NOW });
  let current = run;
  const allRequests = renderPage({
    "GET /api/projects/1/jobs/14": () => ({ status: 200, body: current }),
  });
  const runRequests = () => allRequests.filter((request) => request.url.endsWith("/jobs/14"));
  await screen.findByText("10 / 40");
  expect(runRequests()).toHaveLength(1);

  current = { ...run, progress: { done: 20, total: 40 } };
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByText("20 / 40")).toBeTruthy();
  expect(runRequests()).toHaveLength(2);

  current = {
    ...run,
    status: "succeeded",
    progress: { done: 40, total: 40 },
    finished_at: "2026-12-05T11:00:00Z",
  };
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByText("Done")).toBeTruthy();
  expect(runRequests()).toHaveLength(3);

  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(runRequests()).toHaveLength(3);
});

test("the time the run has been running comes from the server at every refresh", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: NOW });
  let current = run;
  renderPage({ "GET /api/projects/1/jobs/14": () => ({ status: 200, body: current }) });
  await screen.findByText("1 h 0 min");

  current = { ...run, running_seconds: 3900 };
  await act(() => vi.advanceTimersByTimeAsync(5000));

  expect(await screen.findByText("1 h 5 min")).toBeTruthy();
});

const finishedRun: RunDetail = { ...run, status: "succeeded", can_delete: true };
const deleteEndpoint = "DELETE /api/projects/1/jobs/14";
const deleteQuestion = "Delete PHQ-9 · covid_tweets · run #14?";

test("a run the user may not delete has no Delete button", async () => {
  renderPage(answer({ ...finishedRun, can_delete: false }));

  await screen.findByText("Done");
  expect(screen.queryByRole("button", { name: "Delete run" })).toBeNull();
});

test("Delete run asks first, then opens the Runs list without the run and says it was deleted", async () => {
  let isDeleted = false;
  const requests = renderPage(
    {
      "GET /api/projects/1/jobs": () => ({
        status: 200,
        body: {
          items: isDeleted ? [] : [{ ...finishedRun, selection: null }],
          total: isDeleted ? 0 : 1,
          page: 1,
          page_size: 100,
        },
      }),
      "GET /api/projects/1/jobs/14": () =>
        isDeleted
          ? { status: 404, body: { code: "job_not_found", message: "Job not found." } }
          : { status: 200, body: finishedRun },
      [deleteEndpoint]: () => {
        isDeleted = true;
        return { status: 204 };
      },
    },
    { history: ["/projects/1/runs/14", "/projects/1/runs"] },
  );
  // Through the list, so it is in the cache with the run.
  await userEvent.click(await screen.findByText(/covid_tweets/));

  await userEvent.click(await screen.findByRole("button", { name: "Delete run" }));
  const asking = await screen.findByRole("dialog", { name: deleteQuestion });
  expect(within(asking).getByText(/deleted for good. This cannot be undone/)).toBeTruthy();
  expect(within(asking).getByText(/Download the results first/)).toBeTruthy();
  expect(requests.some((request) => request.method === "DELETE")).toBe(false);
  const loadsBefore = requests.filter((request) => request.url.endsWith("/jobs/14")).length;

  await userEvent.click(within(asking).getByRole("button", { name: "Delete run" }));

  expect(await screen.findByRole("heading", { level: 1, name: "Runs" })).toBeTruthy();
  expect(screen.queryByRole("row", { name: /covid_tweets/ })).toBeNull();
  expect(await screen.findByText("PHQ-9 · covid_tweets · run #14 was deleted.")).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  // Only the DELETE itself: the deleted run was not loaded again.
  expect(requests.filter((request) => request.url.endsWith("/jobs/14"))).toHaveLength(
    loadsBefore + 1,
  );

  // To the list, then to the run as it was opened before the list.
  await userEvent.click(screen.getByRole("button", { name: "Back" }));
  await userEvent.click(screen.getByRole("button", { name: "Back" }));
  expect(await screen.findByText(/The run didn't load/)).toBeTruthy();
});

test.each(["failed", "cancelled"] as const)(
  "deleting a %s run does not mention a download, and Keep run sends nothing",
  async (status) => {
    const requests = renderPage(answer({ ...finishedRun, status }));

    await userEvent.click(await screen.findByRole("button", { name: "Delete run" }));
    const dialog = await screen.findByRole("dialog", { name: deleteQuestion });
    expect(within(dialog).queryByText(/Download/)).toBeNull();
    await userEvent.click(within(dialog).getByRole("button", { name: "Keep run" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(requests.some((request) => request.method === "DELETE")).toBe(false);
  },
);

test("deleting a run that is already gone opens the Runs list and says so", async () => {
  const gone = { status: 404, body: { code: "job_not_found", message: "Job not found." } };
  renderPage({
    ...answer(finishedRun),
    "GET /api/projects/1/jobs": {
      status: 200,
      body: { items: [], total: 0, page: 1, page_size: 100 },
    },
    [deleteEndpoint]: gone,
  });

  await userEvent.click(await screen.findByRole("button", { name: "Delete run" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Delete run" }));

  expect(await screen.findByText("No runs yet")).toBeTruthy();
  expect(screen.getByText("PHQ-9 · covid_tweets · run #14 was already deleted.")).toBeTruthy();
  expect(screen.queryByText("Job not found.")).toBeNull();
});

test("when Delete is refused, shows the backend's message and stays on the run", async () => {
  const message =
    "The run is finishing the batch it was on. Try deleting it again in a few minutes.";
  renderPage({
    ...answer({ ...finishedRun, status: "cancelled" }),
    [deleteEndpoint]: { status: 409, body: { code: "job_still_stopping", message } },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Delete run" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Delete run" }));

  expect(await screen.findByText(message)).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByRole("button", { name: "Delete run" })).toBeTruthy();
});

const sampled: RunDetail = {
  ...run,
  params: {
    dataset_id: 7,
    populations: [{ authors: 20, population: null }],
    sample_seed: 927626178,
    posts_per_author: 80,
  },
};

const findParameters = () => findRows("Parameters");

const campsReport = { ...tweets.report, population_counts: { Doctors: 30, Nurses: 10 } };

const describedRun: RunDetail = {
  ...sampled,
  params: {
    ...sampled.params,
    questionnaire_id: "big_five_demo",
    provider: "openrouter",
    model: "z-ai/glm-5.3:free",
    min_words: 30,
  },
  own_parameters: [
    { label: "Questionnaire", value: "Big Five" },
    { label: "Model", value: "GLM 5.3 on OpenRouter" },
  ],
};

test("a run whose analysis words its parameters shows them after the shared rows", async () => {
  renderPage(answer(describedRun));

  await screen.findByText("tweets_data");
  // All of them: nothing of the stored params, such as the questionnaire's id, is added.
  expect(await findParameters()).toEqual([
    ["Dataset", "tweets_data"],
    ["Authors", "A random sample of 20 authors"],
    ["Dates", "All"],
    ["Languages", "All"],
    ["Sample seed", "927626178"],
    ["Questionnaire", "Big Five"],
    ["Model", "GLM 5.3 on OpenRouter"],
  ]);
});

test("another analysis has the same shared rows in the same order", async () => {
  renderPage({
    ...answer({
      ...run,
      type: "emotions",
      params: {
        dataset_id: 7,
        populations: [
          { authors: 20, population: "Doctors" },
          { authors: null, population: "Nurses" },
        ],
        post_filters: [
          { kind: "date_range", first_day: "2021-01-01", last_day: "2021-12-31" },
          { kind: "languages", languages: ["en", "he"] },
        ],
        sample_seed: 7,
      },
      own_parameters: [{ label: "Models", value: "sentiment-base · emotions-base" }],
    }),
    ...datasetsAnswer([{ ...tweets, report: campsReport }]),
  });

  await screen.findByText("tweets_data");
  expect(await findParameters()).toEqual([
    ["Dataset", "tweets_data"],
    ["Authors", "Doctors: a random sample of 20 · Nurses: all"],
    ["Dates", "1 Jan 2021 to 31 Dec 2021"],
    ["Languages", "en, he"],
    ["Sample seed", "7"],
    ["Models", "sentiment-base · emotions-base"],
  ]);
});

test("a run whose analysis words nothing shows its other params as stored", async () => {
  renderPage(answer(run));

  await screen.findByText("tweets_data");
  expect(await findParameters()).toEqual([
    ["Dataset", "tweets_data"],
    ["Authors", "All authors"],
    ["Dates", "All"],
    ["Languages", "All"],
    ["Questionnaire", "PHQ-9"],
    ["Posts per author", "20"],
    ["Sample", '{"seed":42}'],
  ]);
});

test("the page shows without waiting for the datasets", async () => {
  renderPage(answer(sampled), { holdDatasets: true });

  expect(await screen.findByText("10 / 40")).toBeTruthy();
  expect(await findParameters()).toEqual([
    ["Dataset", "Loading…"],
    ["Authors", "Loading…"],
    ["Dates", "All"],
    ["Languages", "All"],
    ["Sample seed", "927626178"],
    ["Posts per author", "80"],
  ]);
});

test.each([
  [
    "the datasets don't load",
    { [datasetsEndpoint]: { status: 500, body: { code: "error", message: "Failed." } } },
  ],
  ["the dataset is gone", datasetsAnswer([])],
])("when %s, the parameters show the dataset's number", async (_, datasets) => {
  renderPage({ ...answer(sampled), ...datasets });

  expect(await screen.findByText("Dataset #7")).toBeTruthy();
  expect(screen.getByText("No population: a random sample of 20")).toBeTruthy();
  expect(screen.getByText("10 / 40")).toBeTruthy();
});
