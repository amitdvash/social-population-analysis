import { ThemeProvider } from "@mui/material/styles";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";

import { fakeApi } from "../api/fakeApi";
import { theme } from "../design-system/theme";
import { TestQueryProvider } from "../test/TestQueryProvider";
import { aProviderModel, readModels } from "./llmModelsTestData";
import { aResumeOption } from "./resumeTestData";
import type { ResumeOption, Run } from "./runs";
import { useResumeRun } from "./useResumeRun";

const run: Run = {
  id: 7,
  project_id: 1,
  type: "questionnaire",
  title: "Big Five · covid_tweets",
  params: {},
  status: "stopped",
  progress: { done: 10, total: 40 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-05T09:00:00Z",
  queued_at: "2026-12-05T09:00:00Z",
  started_at: "2026-12-05T10:00:00Z",
  finished_at: "2026-12-05T11:00:00Z",
};

const local = aResumeOption({
  provider: "ollama",
  provider_label: "Ollama",
  model: "llama3.1:8b",
  label: "Llama 3.1 8B (local)",
  price: "free",
  sends_posts_out: false,
  needs_own_key: false,
  is_current: true,
});
const groq = aResumeOption({ is_current: true });
const noKey = {
  unavailable_code: "missing_key",
  unavailable_reason: "This model needs your own API key.",
} as const;
const openRouter = aResumeOption({
  provider: "openrouter",
  provider_label: "OpenRouter",
  price: "paid",
});

function ResumeButton() {
  const { resume, error, resumeDialog } = useResumeRun(1);
  return (
    <>
      <button onClick={() => void resume(run)}>Resume</button>
      {error}
      {resumeDialog}
    </>
  );
}

async function clickResume(options: ResumeOption[], refusal?: string) {
  const requests = fakeApi({
    "GET /api/projects/1/jobs/7/resume-options": { status: 200, body: options },
    "GET /api/llm-models/openrouter": {
      status: 200,
      body: readModels(aProviderModel({ model: openRouter.model })),
    },
    "POST /api/projects/1/jobs/7/resume": refusal
      ? { status: 409, body: { code: "active_job_limit_reached", message: refusal } }
      : { status: 200, body: { ...run, status: "queued" } },
  });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter>
          <ResumeButton />
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Resume" }));
  return () => requests.filter((request) => request.method === "POST");
}

const confirmButton = () => screen.getByRole<HTMLButtonElement>("button", { name: "Resume run" });

test.each([
  ["nothing to choose", []],
  ["only a ready local model", [local]],
])("a run with %s resumes at once", async (_, options) => {
  const posts = await clickResume(options);

  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(await posts()[0].clone().text()).toBe("");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("the dialog starts at the current provider and says whose account the run uses", async () => {
  const posts = await clickResume([openRouter, groq]);

  const dialog = await screen.findByRole("dialog", {
    name: "Resume Big Five · covid_tweets · run #7?",
  });
  expect(within(dialog).getByText(/continues with the same model, GPT-OSS 20B/)).toBeTruthy();
  expect(within(dialog).getByRole("combobox").textContent).toMatch(/^Groq/);
  expect(within(dialog).getByText(/uses your own Groq account/)).toBeTruthy();
  // 10 of the run's 40 authors are done.
  expect(
    within(dialog).getByText(/^Posts of up to 30 authors will be sent to Groq, a third party/),
  ).toBeTruthy();
  await userEvent.click(confirmButton());

  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(await posts()[0].clone().json()).toEqual({
    provider: "groq",
    model: "openai/gpt-oss-20b",
  });
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("without a key for the current provider, it links to Settings and offers the others", async () => {
  await clickResume([{ ...groq, ...noKey }, openRouter]);

  const dialog = await screen.findByRole("dialog");
  const link = within(dialog).getByRole("link", { name: "Settings › LLM account" });
  expect(link.getAttribute("href")).toBe("/settings?tab=llm-account");
  expect(confirmButton().disabled).toBe(true);

  await userEvent.click(within(dialog).getByRole("combobox"));
  const locked = screen.getByRole("option", { name: /^Groq .* needs your API key$/ });
  expect(locked.getAttribute("aria-disabled")).toBe("true");
  await userEvent.click(screen.getByRole("option", { name: "OpenRouter · paid" }));

  expect(confirmButton().disabled).toBe(false);
});

test("a paid provider shows its price in the same dialog", async () => {
  await clickResume([{ ...openRouter, is_current: true }]);

  const dialog = await screen.findByRole("dialog");
  expect(
    await within(dialog).findByText(/OpenRouter charges your own account.*\$2\.00 in and \$10/),
  ).toBeTruthy();
});

test("a model that is not ready says why", async () => {
  const reason = "The local model service is not answering.";
  await clickResume([{ ...local, unavailable_code: "not_ready", unavailable_reason: reason }]);

  expect(await screen.findByText(`Ollama: ${reason}`)).toBeTruthy();
  expect(confirmButton().disabled).toBe(true);
});

test("a run whose provider is gone asks to choose another", async () => {
  await clickResume([openRouter]);

  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByRole("combobox").textContent).toBe("Choose a provider");
  expect(confirmButton().disabled).toBe(true);
});

test("a refused resume closes the dialog and shows the reason", async () => {
  await clickResume([groq], "You have 2 active runs.");
  await screen.findByRole("dialog");

  await userEvent.click(confirmButton());

  expect(await screen.findByText("You have 2 active runs.")).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});
