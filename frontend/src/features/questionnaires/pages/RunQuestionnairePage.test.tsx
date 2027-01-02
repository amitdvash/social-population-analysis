import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { aProviderModel, readModels } from "../../../shared/llmModelsTestData";
import type { LlmUsage } from "../../../shared/llmUsage";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import {
  choicesRoutes,
  dataset,
  freeModel,
  groqModel,
  localModel,
  lockedModel,
  succeeded,
  untestedModel,
} from "../testData";
import { QuestionnaireRunsPage } from "./QuestionnaireRunsPage";
import { RunQuestionnairePage } from "./RunQuestionnairePage";

const START = "POST /api/projects/1/questionnaire-runs";

afterEach(() => {
  vi.useRealTimers();
});

function renderPage(routes: FakeRoutes = {}) {
  const requests = fakeApi({ ...choicesRoutes, ...routes });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires/new"]}>
          <Routes>
            <Route
              path="projects/:projectId/questionnaires/new"
              element={<RunQuestionnairePage />}
            />
            <Route path="projects/:projectId/questionnaires" element={<QuestionnaireRunsPage />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  return requests;
}

async function choose(field: string, option: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: field }));
  await userEvent.click(screen.getByRole("option", { name: option }));
}

async function fillForm() {
  await choose("Questionnaire", "Big Five (2 items, 1–5)");
  await choose("Dataset", "covid_healthcare_workers · 4,120 authors");
}

const summaryValue = (label: string) =>
  screen.getByText(label, { selector: "dt" }).nextElementSibling?.textContent;

const startButton = () => screen.getByRole("button", { name: "Start run" }) as HTMLButtonElement;

test("the summary follows the chosen dataset and posts per author", async () => {
  renderPage();
  const posts = await screen.findByLabelText("Posts per author");
  expect(startButton().disabled).toBe(true);

  await fillForm();
  expect(summaryValue("Authors")).toBe("4,120");
  expect(summaryValue("Posts")).toBe("Up to 82,400");

  await userEvent.clear(posts);
  await userEvent.type(posts, "10");
  expect(summaryValue("Posts")).toBe("Up to 41,200");
  expect(summaryValue("Words")).toBe("About 1,030,000");
});

test("Start run sends the chosen settings, and the new run is in the list as queued", async () => {
  const bodies: unknown[] = [];
  const queued = { ...succeeded, status: "queued", finished_at: null };
  let started = false;
  const requests = renderPage({
    [START]: () => {
      started = true;
      return { status: 201, body: queued };
    },
    "GET /api/projects/1/questionnaire-runs": () => {
      const items = started ? [queued] : [];
      return { status: 200, body: { items, total: items.length, page: 1, page_size: 100 } };
    },
  });
  await fillForm();

  await userEvent.click(startButton());

  const cell = await screen.findByRole("gridcell", { name: "Big Five" });
  expect(within(cell.closest("[role=row]") as HTMLElement).getByText("Queued")).toBeTruthy();
  for (const request of requests) if (request.method === "POST") bodies.push(await request.json());
  expect(bodies).toEqual([
    {
      questionnaire_id: "big_five_demo",
      dataset_id: 2,
      provider: "ollama",
      model: "llama3.1:8b",
      posts_per_author: 20,
    },
  ]);
});

test("a run can score a sample of one population and skip another", async () => {
  const bodies: unknown[] = [];
  const requests = renderPage({ [START]: { status: 201, body: succeeded } });
  await fillForm();
  expect(screen.queryByRole("checkbox")).toBeNull();

  await choose("Authors to score", "Choose per population");
  await userEvent.type(screen.getByLabelText("How many of Doctors"), "20");
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));

  expect(screen.queryByLabelText("How many of Nurses")).toBeNull();
  expect(summaryValue("Authors")).toBe("20 (Doctors 20 of 2,310)");
  expect(summaryValue("Posts")).toBe("Up to 400");
  await userEvent.click(startButton());
  await waitFor(() => expect(requests.some(({ method }) => method === "POST")).toBe(true));
  for (const request of requests) if (request.method === "POST") bodies.push(await request.json());
  expect(bodies).toMatchObject([{ populations: [{ population: "Doctors", authors: 20 }] }]);
});

test("a sample larger than its population can't start", async () => {
  renderPage();
  await fillForm();
  await choose("Authors to score", "Choose per population");

  await userEvent.type(screen.getByLabelText("How many of Nurses"), "5000");

  expect(screen.getByText("Enter a whole number from 1 to 1,810.")).toBeTruthy();
  expect(summaryValue("Authors")).toBe("—");
  expect(startButton().disabled).toBe(true);
});

test("choosing another dataset scores every author again", async () => {
  const other = { ...dataset, id: 3, name: "firefighters" };
  renderPage({
    "GET /api/projects/1/datasets": {
      status: 200,
      body: { items: [dataset, other], total: 2, page: 1, page_size: 100 },
    },
  });
  await fillForm();
  await choose("Authors to score", "Choose per population");

  await choose("Dataset", "firefighters · 4,120 authors");

  expect(screen.getByRole("combobox", { name: "Authors to score" }).textContent).toBe(
    "All authors (4,120)",
  );
  expect(screen.queryByRole("checkbox")).toBeNull();
});

test("a dataset uploaded while the form is open doesn't change the chosen one", async () => {
  const bodies: unknown[] = [];
  const newer = { ...dataset, id: 3, name: "newer" };
  let items = [dataset];
  const requests = renderPage({
    "GET /api/projects/1/datasets": () => ({
      status: 200,
      body: { items, total: items.length, page: 1, page_size: 100 },
    }),
    [START]: { status: 201, body: succeeded },
  });
  await fillForm();

  items = [newer, dataset];
  act(() => {
    window.dispatchEvent(new Event("offline"));
    window.dispatchEvent(new Event("online"));
  });
  await userEvent.click(screen.getByRole("combobox", { name: "Dataset" }));
  await screen.findByRole("option", { name: /^newer/ });
  await userEvent.keyboard("{Escape}");
  await userEvent.click(startButton());

  await waitFor(() => expect(requests.some(({ method }) => method === "POST")).toBe(true));
  for (const request of requests) if (request.method === "POST") bodies.push(await request.json());
  expect(bodies).toMatchObject([{ dataset_id: dataset.id }]);
});

test("a run that can't start says why and stays on the form", async () => {
  renderPage({
    [START]: {
      status: 409,
      body: { code: "active_job_limit_reached", message: "You already have 2 active runs." },
    },
  });
  await fillForm();

  await userEvent.click(startButton());

  expect(await screen.findByText("You already have 2 active runs.")).toBeTruthy();
  expect(startButton().disabled).toBe(false);
});

const withModels = (...models: unknown[]): FakeRoutes => ({
  "GET /api/questionnaires/models": { status: 200, body: models },
});

test("an outside model says that posts leave the server and what a free account gets", async () => {
  renderPage(withModels(localModel, groqModel));
  expect(
    await screen.findByText("Author posts are not sent to any outside service for this run."),
  ).toBeTruthy();

  await choose("LLM", "GPT-OSS 120B · Groq · free up to a daily limit, or paid");

  expect(
    screen.getByText("Author posts will be sent to an outside service, Groq, for this run."),
  ).toBeTruthy();
  expect(
    screen.getByText(/A free account gets about 100 requests and 200,000 tokens a day/),
  ).toBeTruthy();
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();
});

test("a run over a free account's daily requests or tokens says it takes more than a day", async () => {
  renderPage(withModels(groqModel));
  await fillForm();
  await choose("LLM", "GPT-OSS 120B · Groq · free up to a daily limit, or paid");
  expect(screen.getByText(/will not finish in one day/).textContent).toContain(
    "up to 4,120 requests",
  );

  await choose("Authors to score", "Choose per population");
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  const sample = screen.getByLabelText("How many of Doctors");
  await userEvent.type(sample, "100");
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();

  // Within the 100 requests, but with 80 posts each over the 200,000 tokens.
  const posts = screen.getByLabelText("Posts per author");
  await userEvent.clear(posts);
  await userEvent.type(posts, "80");
  expect(screen.getByText(/will not finish in one day/)).toBeTruthy();
});

test("a free outside model says how many requests a day it allows", async () => {
  renderPage(withModels(freeModel));
  await fillForm();
  await choose("LLM", "GLM 5.3 · OpenRouter · free, about 50 requests a day");

  expect(screen.getByText(/This model is free/).textContent).toContain(
    "about 50 requests a day to its free models",
  );
  expect(screen.getByText(/will not finish in one day/).textContent).toContain(
    "up to 4,120 requests, one per author. When",
  );

  await choose("Authors to score", "Choose per population");
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  await userEvent.type(screen.getByLabelText("How many of Doctors"), "50");
  // However many tokens they take: only the requests are limited.
  const posts = screen.getByLabelText("Posts per author");
  await userEvent.clear(posts);
  await userEvent.type(posts, "80");
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();
});

const PAID_MODEL = "Maker: Quartz 30B · OpenRouter · paid";
const openRouterModels: FakeRoutes = {
  "GET /api/llm-models/openrouter": { status: 200, body: readModels(aProviderModel()) },
};

test("a paid model shows who pays and its price, and has no daily limit", async () => {
  renderPage({ ...withModels(untestedModel), ...openRouterModels });
  await fillForm();
  await choose("LLM", PAID_MODEL);

  expect(
    await screen.findByText(
      "This model is paid: OpenRouter charges your own account there. Its listed price is $2.00 in and $10.00 out per million tokens.",
    ),
  ).toBeTruthy();
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();
});

test("a model we never tried says so only once it is chosen", async () => {
  renderPage({ ...withModels(groqModel, untestedModel), ...openRouterModels });
  await choose("LLM", "GPT-OSS 120B · Groq · free up to a daily limit, or paid");
  expect(screen.queryByText(/not tested/)).toBeNull();

  await choose("LLM", PAID_MODEL);

  expect(screen.getByText(/This model is not tested: it may not return the format/)).toBeTruthy();
});

test("an installation with outside models links to where to turn on more of them", async () => {
  renderPage(withModels(localModel, groqModel));

  const link = await screen.findByRole("link", { name: "Turn on more models in Settings" });
  expect(link.getAttribute("href")).toBe("/settings?tab=llm-account");
});

test("without an outside model there is no link to turn on more", async () => {
  renderPage();

  await screen.findByRole("combobox", { name: "LLM" });
  expect(screen.queryByRole("link", { name: "Turn on more models in Settings" })).toBeNull();
});

const posted = (requests: Request[]) => requests.filter(({ method }) => method === "POST");

test("an outside model sends nothing until the user agrees to where the posts go", async () => {
  const requests = renderPage({
    ...withModels(untestedModel),
    ...openRouterModels,
    [START]: { status: 201, body: succeeded },
    "GET /api/projects/1/questionnaire-runs": {
      status: 200,
      body: { items: [], total: 0, page: 1, page_size: 100 },
    },
  });
  await fillForm();
  await choose("LLM", PAID_MODEL);

  await userEvent.click(startButton());
  const dialog = within(await screen.findByRole("dialog", { name: "Send posts to OpenRouter?" }));
  expect(
    dialog.getByText(
      "Posts of up to 4,120 authors will be sent to OpenRouter, a third party. OpenRouter and the company that runs the model may store them or use them for training.",
    ),
  ).toBeTruthy();
  expect(
    await dialog.findByText(/charges your own account there.*\$2\.00 in and \$10\.00 out/),
  ).toBeTruthy();
  await userEvent.click(dialog.getByRole("button", { name: "Cancel" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(posted(requests)).toHaveLength(0);

  await userEvent.click(startButton());
  await userEvent.click(await screen.findByRole("button", { name: "Send and start run" }));

  await waitFor(() => expect(posted(requests)).toHaveLength(1));
  expect(await posted(requests)[0].json()).toMatchObject({
    provider: "openrouter",
    model: "maker/quartz-30b:v1",
  });
});

test("a provider that is down hides only the price, and the run can start", async () => {
  const requests = renderPage({
    ...withModels(untestedModel),
    "GET /api/llm-models/openrouter": { status: 500, body: { code: "x", message: "x" } },
    [START]: { status: 409, body: { code: "active_job_limit_reached", message: "Too many runs." } },
  });
  await fillForm();
  await choose("LLM", PAID_MODEL);
  expect(await screen.findByText(/Its price could not be read now/)).toBeTruthy();

  await userEvent.click(startButton());
  await userEvent.click(await screen.findByRole("button", { name: "Send and start run" }));

  // A refusal goes back to the form, which says why.
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByText("Too many runs.")).toBeTruthy();
  expect(posted(requests)).toHaveLength(1);
});

test("a model without the user's key can't be chosen, and links to where to add it", async () => {
  renderPage(withModels(localModel, lockedModel));
  const field = await screen.findByRole("combobox", { name: "LLM" });

  const link = screen.getByRole("link", { name: "Settings › LLM account" });
  expect(link.getAttribute("href")).toBe("/settings?tab=llm-account");
  expect(link.parentElement?.textContent).toContain("To use the models of OpenRouter, add");
  await userEvent.click(field);
  const option = screen.getByRole("option", {
    name: "GPT-OSS 120B · OpenRouter · paid · needs your API key",
  });
  expect(option.getAttribute("aria-disabled")).toBe("true");
});

test("an outside model is never chosen for the user, even when no local one is ready", async () => {
  const notReady = { ...localModel, unavailable_code: "not_ready", unavailable_reason: "Missing." };
  renderPage(withModels(notReady, groqModel));
  await fillForm();

  expect(screen.getByRole("combobox", { name: "LLM" }).textContent).toBe(
    "Llama 3.1 8B (local) · not ready",
  );
  expect(startButton().disabled).toBe(true);
});

test("a run can't start while every model needs a key", async () => {
  renderPage(withModels(lockedModel));
  await fillForm();

  expect(startButton().disabled).toBe(true);
  expect(screen.queryByText(/This page checks again/)).toBeNull();
});

test("a run can't start until its model is ready, and the form notices when it is", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let reason: string | null = "The model is still downloading.";
  renderPage({
    "GET /api/questionnaires/models": () => ({
      status: 200,
      body: [
        {
          ...localModel,
          unavailable_code: reason === null ? null : "not_ready",
          unavailable_reason: reason,
        },
      ],
    }),
    // The feature waits for the same model, so it is not ready either.
    "GET /api/features": () => ({
      status: 200,
      body: [
        {
          key: "questionnaires",
          ready: reason === null,
          reason: reason && `No language model can answer yet. Local: ${reason}`,
        },
      ],
    }),
  });
  await fillForm();
  // One warning, the model's: the feature's would say the same.
  expect(screen.getAllByText(/The model is still downloading\./)).toHaveLength(1);
  expect(startButton().disabled).toBe(true);

  reason = null;
  // The models refresh every 5 s, the features every 10 s.
  await act(() => vi.advanceTimersByTimeAsync(10_000));

  await waitFor(() => expect(startButton().disabled).toBe(false));
  expect(screen.queryByText(/The model is still downloading\./)).toBeNull();
});

test("a feature that is not ready for another reason says so above the start button", async () => {
  renderPage({
    "GET /api/features": {
      status: 200,
      body: [{ key: "questionnaires", ready: false, reason: "The setup failed." }],
    },
  });
  await fillForm();

  expect(await screen.findByText("New runs can't start yet. The setup failed.")).toBeTruthy();
  expect(startButton().disabled).toBe(true);
});

test("a model that is not ready can't be chosen, and the first ready one is", async () => {
  const other = { ...localModel, model: "qwen", label: "Qwen (local)" };
  renderPage({
    "GET /api/questionnaires/models": {
      status: 200,
      body: [
        { ...localModel, unavailable_code: "not_ready", unavailable_reason: "Missing." },
        other,
      ],
    },
  });
  const field = await screen.findByRole("combobox", { name: "LLM" });
  expect(field.textContent).toBe("Qwen (local)");

  await userEvent.click(field);

  const option = screen.getByRole("option", { name: "Llama 3.1 8B (local) · not ready" });
  expect(option.getAttribute("aria-disabled")).toBe("true");
});

test("posts per author must be a whole number up to the API's limit", async () => {
  renderPage();
  const posts = await screen.findByLabelText("Posts per author");
  await fillForm();

  await userEvent.clear(posts);
  await userEvent.type(posts, "500");

  expect(screen.getByText("Enter a whole number from 1 to 80.")).toBeTruthy();
  expect(startButton().disabled).toBe(true);
});

test("a project with no datasets says to upload one first", async () => {
  renderPage({
    "GET /api/projects/1/datasets": {
      status: 200,
      body: { items: [], total: 0, page: 1, page_size: 100 },
    },
  });

  expect(await screen.findByText(/This project has no datasets yet/)).toBeTruthy();
});

type Quota = LlmUsage["quotas"][number];

/** The answer of a provider that reports one limit on the model. */
const usageRoute = (
  { provider, model, label }: typeof groqModel,
  quota: Partial<Quota>,
  is_paid: boolean | null = false,
): FakeRoutes => ({
  [`GET /api/llm-keys/${provider}/usage`]: {
    status: 200,
    body: {
      models: [{ model, label }],
      quotas: [
        {
          models: [model],
          unit: "daily_requests",
          limit: 50,
          remaining: 37,
          resets_at: "2031-05-10T12:00:00Z",
          read_at: null,
          ...quota,
        },
      ],
      is_paid,
    } satisfies LlmUsage,
  },
});

async function scoreDoctors(count: number) {
  await choose("Authors to score", "Choose per population");
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  await userEvent.type(screen.getByLabelText("How many of Doctors"), String(count));
}

/** Chooses the model once the list shows what is left. */
async function chooseReported(option: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: "LLM" }));
  await userEvent.click(await screen.findByRole("option", { name: option }));
}

test("the list and the chosen model show how many requests are really left", async () => {
  const requests = renderPage({
    ...withModels(localModel, freeModel, { ...groqModel, unavailable_code: "missing_key" }),
    ...usageRoute(freeModel, {}),
  });
  await fillForm();
  await chooseReported("GLM 5.3 · OpenRouter · free · 37 of 50 left today");

  expect(
    screen.getByText(/^37 of 50 requests left today, back to 50 by 10 May 2031, \d\d:\d\d\.$/),
  ).toBeTruthy();
  expect(screen.queryByText(/about 50 requests a day/)).toBeNull();
  // Neither the local model nor a provider without a key has anything to ask.
  expect(requests.filter(({ url }) => url.endsWith("/usage"))).toHaveLength(1);
});

test("a run that needs more requests than are left warns with the real number, and can start", async () => {
  renderPage({ ...withModels(freeModel), ...usageRoute(freeModel, {}) });
  await fillForm();
  await chooseReported("GLM 5.3 · OpenRouter · free · 37 of 50 left today");

  // Within the documented 50 a day, but not within what is left of them.
  await scoreDoctors(40);
  expect(screen.getByText(/^This run needs up to/).textContent).toContain(
    "up to 40 requests, one per author, and only 37 are left",
  );
  expect(startButton().disabled).toBe(false);

  await userEvent.clear(screen.getByLabelText("How many of Doctors"));
  await userEvent.type(screen.getByLabelText("How many of Doctors"), "37");
  expect(screen.queryByText(/^This run needs up to/)).toBeNull();
});

test("a used-up limit says so and names the same model at other providers", async () => {
  const openRouterModel = { ...lockedModel, unavailable_code: null, unavailable_reason: null };
  renderPage({
    ...withModels(localModel, freeModel, groqModel, openRouterModel),
    ...usageRoute(groqModel, { limit: 100, remaining: 0, read_at: new Date().toISOString() }),
    ...usageRoute(openRouterModel, { unit: "usd", limit: 20, remaining: 17.5 }, true),
  });
  await fillForm();
  await userEvent.click(await screen.findByRole("combobox", { name: "LLM" }));
  // A number from an earlier reply says when it was read.
  await userEvent.click(
    await screen.findByRole("option", {
      name: /^GPT-OSS 120B · Groq · free · none left as of \d\d:\d\d$/,
    }),
  );

  const warning = screen.getByText(/^Nothing was left for this model on your Groq account as of/);
  expect(warning.textContent).toMatch(
    /as of \d\d:\d\d, and some may be back since then\. A run you start now may stop at once\. You can resume it when the limit is back\./,
  );
  expect(warning.textContent).toContain(
    "You can also choose GPT-OSS 120B · OpenRouter · paid · $17.50 of $20.00 left.",
  );
  expect(warning.textContent).not.toContain("GLM");
  expect(startButton().disabled).toBe(false);
});

test("a paid account is not warned about the free plan's limits", async () => {
  renderPage({
    ...withModels(groqModel),
    ...usageRoute(groqModel, { limit: 500_000, remaining: 499_000 }, true),
  });
  await fillForm();
  await chooseReported("GPT-OSS 120B · Groq · paid · 499,000 of 500,000 left today");

  expect(screen.getByText(/Your Groq account is on a paid plan/)).toBeTruthy();
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();
});

test("the documented tokens still warn when only the requests are reported", async () => {
  renderPage({
    ...withModels(groqModel),
    ...usageRoute(groqModel, { limit: 100, remaining: 100 }),
  });
  await fillForm();
  await chooseReported("GPT-OSS 120B · Groq · free · 100 of 100 left today");
  await scoreDoctors(100);
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();
  const posts = screen.getByLabelText("Posts per author");
  await userEvent.clear(posts);
  await userEvent.type(posts, "80");

  expect(screen.getByText(/will not finish in one day/)).toBeTruthy();
  expect(screen.getByText(/how many of them are left is unknown/)).toBeTruthy();
});

test("a provider that is slow or fails leaves the form as it was, with the documented limit", async () => {
  let answer = () => {};
  renderPage(withModels(localModel, freeModel, groqModel));
  const answerNow = vi.mocked(fetch).getMockImplementation();
  vi.mocked(fetch).mockImplementation(async (input, init) => {
    const { pathname } = new URL((input as Request).url);
    if (pathname === "/api/llm-keys/openrouter/usage") {
      await new Promise<void>((resolve) => (answer = resolve));
    }
    return answerNow!(input, init);
  });
  await fillForm();
  await choose("LLM", "GLM 5.3 · OpenRouter · free, about 50 requests a day");
  expect(screen.getByText("Checking how much is left…")).toBeTruthy();
  expect(screen.getByText(/will not finish in one day/)).toBeTruthy();
  expect(startButton().disabled).toBe(false);

  // No route answers, so the request fails.
  act(() => answer());

  expect(
    await screen.findByText(
      "How much is left is unknown now: it could not be read from OpenRouter.",
    ),
  ).toBeTruthy();
  expect(startButton().disabled).toBe(false);
});

test("a number that can no longer be read leaves the screen", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let isUp = true;
  const { [`GET /api/llm-keys/openrouter/usage`]: reported } = usageRoute(freeModel, {});
  renderPage({
    ...withModels(freeModel),
    "GET /api/llm-keys/openrouter/usage": () =>
      isUp && typeof reported === "object"
        ? reported
        : { status: 502, body: { code: "llm_request_failed", message: "Down." } },
  });
  await chooseReported("GLM 5.3 · OpenRouter · free · 37 of 50 left today");

  isUp = false;
  await act(() => vi.advanceTimersByTimeAsync(60_000));

  expect(await screen.findByText(/^How much is left is unknown now/)).toBeTruthy();
  expect(screen.queryByText(/37 of 50/)).toBeNull();
});

const openRouterGptOss = { ...lockedModel, unavailable_code: null, unavailable_reason: null };

test.each([
  { why: "needs a key", other: { ...groqModel, unavailable_code: "missing_key" }, routes: {} },
  {
    why: "is used up too",
    other: groqModel,
    routes: usageRoute(groqModel, { limit: 100, remaining: 0 }),
  },
])("a used-up limit does not offer the same model where it $why", async ({ other, routes }) => {
  renderPage({
    ...withModels(openRouterGptOss, other),
    ...usageRoute(openRouterGptOss, { unit: "usd", limit: 20, remaining: 0 }),
    ...routes,
  });
  await chooseReported("GPT-OSS 120B · OpenRouter · paid · none left");

  expect(
    await screen.findByText(/^Nothing is left for this model on your OpenRouter account\./),
  ).toBeTruthy();
  await waitFor(() => expect(screen.queryByText(/You can also choose/)).toBeNull());
});

test.each([
  {
    resets_at: null,
    advice: "Raise the limit in your OpenRouter account, and then resume the run.",
  },
  {
    resets_at: "2031-05-10T12:00:00Z",
    advice:
      "Raise the limit in your OpenRouter account or wait until it is back, and then resume the run.",
  },
])("a used-up budget says how the run can go on: $advice", async ({ resets_at, advice }) => {
  renderPage({
    ...withModels(openRouterGptOss),
    ...usageRoute(openRouterGptOss, { unit: "usd", limit: 20, remaining: 0, resets_at }),
  });
  await chooseReported("GPT-OSS 120B · OpenRouter · paid · none left");

  const warning = screen.getByText(/^Nothing is left for this model/).textContent;
  expect(warning).toContain(advice);
  expect(warning).not.toContain("when the limit is back");
});

test("a warning on a number from an earlier reply says when it was read", async () => {
  renderPage({
    ...withModels(groqModel),
    ...usageRoute(groqModel, { limit: 100, remaining: 88, read_at: new Date().toISOString() }),
  });
  await fillForm();
  await userEvent.click(await screen.findByRole("combobox", { name: "LLM" }));
  await userEvent.click(await screen.findByRole("option", { name: /88 of 100 left as of/ }));

  expect(screen.getByText(/^This run needs up to/).textContent).toMatch(
    /and only 88 were left as of \d\d:\d\d\. When/,
  );
});
