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
  everyPost,
  flexibleModel,
  freeModel,
  groqModel,
  localModel,
  lockedModel,
  postScope,
  runsRoute,
  succeeded,
  untestedModel,
} from "../testData";
import { QuestionnaireRunsPage } from "../pages/QuestionnaireRunsPage";

const START = "POST /api/projects/1/questionnaire-runs";
const COUNT = "POST /api/projects/1/datasets/2/selection-count";

afterEach(() => {
  vi.useRealTimers();
});

/** Opens the dialog from the runs list, as the researcher does. */
async function openDialog(routes: FakeRoutes = {}, beforeOpening = () => {}) {
  const requests = fakeApi({ ...choicesRoutes, ...runsRoute([succeeded]), ...routes });
  beforeOpening();
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires"]}>
          <Routes>
            <Route path="projects/:projectId/questionnaires" element={<QuestionnaireRunsPage />} />
            <Route path="projects/:projectId/runs/:runId" element={<h1>Run progress</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  const button = screen.getByRole("button", { name: "Run questionnaire" }) as HTMLButtonElement;
  await waitFor(() => expect(button.disabled).toBe(false));
  await userEvent.click(button);
  await screen.findByRole("dialog", { name: "Run questionnaire" });
  return requests;
}

async function choose(field: string, option: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: field }));
  await userEvent.click(screen.getByRole("option", { name: option }));
}

const summaryValue = (label: string) =>
  screen.getByText(label, { selector: "dt" }).nextElementSibling?.textContent;

/** Waits for the count of a changed scope, which takes over 1 s on a busy test machine. */
const authorsCounted = (authors: string) =>
  waitFor(() => expect(summaryValue("Authors")).toBe(authors), { timeout: 3000 });

async function fillForm() {
  await choose("Questionnaire", "Big Five (2 items, 1–5)");
  await choose("Dataset", "covid_healthcare_workers · 88,000 posts");
  await authorsCounted("4,120");
}

/** What the form sent to start runs; counting the scope is a POST too. */
async function startedRuns(requests: Request[]) {
  const isStart = ({ method, url }: Request) =>
    method === "POST" && url.endsWith("/questionnaire-runs");
  await waitFor(() => expect(requests.some(isStart)).toBe(true));
  return Promise.all(requests.filter(isStart).map((request) => request.clone().json()));
}

const startButton = () => screen.getByRole("button", { name: "Start run" }) as HTMLButtonElement;

test("the summary follows the chosen dataset and posts per author", async () => {
  await openDialog();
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

test("Start run sends the chosen settings and opens the new run", async () => {
  const requests = await openDialog({ [START]: { status: 201, body: succeeded } });
  await fillForm();

  await userEvent.click(startButton());

  expect(await screen.findByRole("heading", { name: "Run progress" })).toBeTruthy();
  expect(await startedRuns(requests)).toEqual([
    {
      questionnaire_id: "big_five_demo",
      dataset_id: 2,
      provider: "ollama",
      model: "llama3.1:8b",
      text_per_author: "standard",
      posts_per_author: 20,
      min_words: 30,
    },
  ]);
});

test("a run can score a sample of one population and skip another", async () => {
  const requests = await openDialog({ [START]: { status: 201, body: succeeded } });
  await fillForm();
  expect(screen.queryByRole("checkbox")).toBeNull();

  await choose("Authors to score", "Choose per population");
  await userEvent.type(screen.getByLabelText("How many of Doctors"), "20");
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));

  expect(screen.queryByLabelText("How many of Nurses")).toBeNull();
  await authorsCounted("20");
  expect(summaryValue("Posts")).toBe("Up to 400");
  await userEvent.click(startButton());
  expect(await startedRuns(requests)).toMatchObject([
    { populations: [{ population: "Doctors", authors: 20 }] },
  ]);
});

test("a run can read only some languages, and the summary counts what matches", async () => {
  const hebrew = {
    authors: 900,
    posts: 5000,
    populations: [
      { population: "Doctors", authors: 500, posts: 3000 },
      { population: "Nurses", authors: 400, posts: 2000 },
    ],
  };
  let counts = 0;
  const requests = await openDialog({
    [START]: { status: 201, body: succeeded },
    [COUNT]: () => ({ status: 200, body: counts++ === 0 ? everyPost : hebrew }),
  });
  await fillForm();

  await choose("Languages", "he · 28,000 posts");
  await userEvent.keyboard("{Escape}");

  // The first count no longer describes the choice, so no run can start on it.
  expect(startButton().disabled).toBe(true);
  await authorsCounted("900");
  expect(summaryValue("Posts")).toBe("Up to 5,000");
  await userEvent.click(startButton());
  expect(await startedRuns(requests)).toMatchObject([
    { post_filters: [{ kind: "languages", languages: ["he"] }] },
  ]);
});

test("a choice that matches no post can't start, and says why", async () => {
  await openDialog({
    [COUNT]: { status: 200, body: { authors: 0, posts: 0, populations: [] } },
  });
  await choose("Questionnaire", "Big Five (2 items, 1–5)");
  await choose("Dataset", "covid_healthcare_workers · 88,000 posts");

  expect(
    await screen.findByText(/^No posts match this choice/, {}, { timeout: 3000 }),
  ).toBeTruthy();
  expect(summaryValue("Authors")).toBe("—");
  expect(startButton().disabled).toBe(true);
});

test("a sample larger than its population can't start", async () => {
  await openDialog();
  await fillForm();
  await choose("Authors to score", "Choose per population");

  await userEvent.type(screen.getByLabelText("How many of Nurses"), "5000");

  expect(screen.getByText("Enter a whole number from 1 to 1,810.")).toBeTruthy();
  expect(summaryValue("Authors")).toBe("—");
  expect(startButton().disabled).toBe(true);
});

test("choosing another dataset scores every author again", async () => {
  const other = { ...dataset, id: 3, name: "firefighters" };
  await openDialog({
    "GET /api/projects/1/datasets": {
      status: 200,
      body: { items: [dataset, other], total: 2, page: 1, page_size: 100 },
    },
    "GET /api/projects/1/datasets/3/post-scope": { status: 200, body: postScope },
    "POST /api/projects/1/datasets/3/selection-count": { status: 200, body: everyPost },
  });
  await fillForm();
  await choose("Authors to score", "Choose per population");

  await choose("Dataset", "firefighters · 88,000 posts");

  expect(screen.getByRole("combobox", { name: "Authors to score" }).textContent).toBe(
    "All authors (4,120)",
  );
  expect(screen.queryByRole("checkbox")).toBeNull();
});

test("a dataset uploaded while the form is open doesn't change the chosen one", async () => {
  const newer = { ...dataset, id: 3, name: "newer" };
  let items = [dataset];
  const requests = await openDialog({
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

  expect(await startedRuns(requests)).toMatchObject([{ dataset_id: dataset.id }]);
});

test.each(["Posts per author", "Minimum words per author"])(
  "a run that can't start says why, until %s changes",
  async (field) => {
    await openDialog({
      [START]: {
        status: 409,
        body: { code: "active_job_limit_reached", message: "You already have 2 active runs." },
      },
    });
    await fillForm();

    await userEvent.click(startButton());

    expect(await screen.findByText("You already have 2 active runs.")).toBeTruthy();
    expect(startButton().disabled).toBe(false);

    // The refusal was of the choice as it was.
    await userEvent.type(screen.getByLabelText(field), "{Backspace}");
    expect(screen.queryByText("You already have 2 active runs.")).toBeNull();
  },
);

const withModels = (...models: unknown[]): FakeRoutes => ({
  "GET /api/questionnaires/models": { status: 200, body: models },
});

test("an outside model says that posts leave the server and what a free account gets", async () => {
  await openDialog(withModels(localModel, groqModel));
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
  await openDialog(withModels(groqModel));
  await fillForm();
  await choose("LLM", "GPT-OSS 120B · Groq · free up to a daily limit, or paid");
  expect(screen.getByText(/will not finish in one day/).textContent).toContain(
    "up to 4,120 requests",
  );

  await choose("Authors to score", "Choose per population");
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  const sample = screen.getByLabelText("How many of Doctors");
  await userEvent.type(sample, "100");
  await authorsCounted("100");
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();

  // Within the 100 requests, but with 80 posts each over the 200,000 tokens.
  const posts = screen.getByLabelText("Posts per author");
  await userEvent.clear(posts);
  await userEvent.type(posts, "80");
  expect(screen.getByText(/will not finish in one day/)).toBeTruthy();
});

test("a free outside model says how many requests a day it allows", async () => {
  await openDialog(withModels(freeModel));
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
  await authorsCounted("50");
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
  await openDialog({ ...withModels(untestedModel), ...openRouterModels });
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
  await openDialog({ ...withModels(groqModel, untestedModel), ...openRouterModels });
  await choose("LLM", "GPT-OSS 120B · Groq · free up to a daily limit, or paid");
  expect(screen.queryByText(/not tested/)).toBeNull();

  await choose("LLM", PAID_MODEL);

  expect(screen.getByText(/This model is not tested: it may not return the format/)).toBeTruthy();
});

test("with every model turned off, the form links to where to turn one on", async () => {
  await openDialog(withModels());

  expect((await screen.findByRole("combobox", { name: "LLM" })).textContent).toBe("No model is on");
  const link = screen.getByRole("link", { name: "Turn models on or off in Settings" });
  expect(link.getAttribute("href")).toBe("/settings?tab=llm-account");
});

const posted = (requests: Request[]) =>
  requests.filter(({ method, url }) => method === "POST" && url.endsWith("/questionnaire-runs"));

const confirmation = (provider: string) =>
  screen.findByRole("dialog", { name: `Send posts to ${provider}?` });

const confirmationClosed = () =>
  waitFor(() => expect(screen.queryByRole("dialog", { name: /^Send posts/ })).toBeNull());

test("an outside model sends nothing until the user agrees to where the posts go", async () => {
  const requests = await openDialog({
    ...withModels(untestedModel),
    ...openRouterModels,
    [START]: { status: 201, body: succeeded },
  });
  await fillForm();
  await choose("LLM", PAID_MODEL);

  await userEvent.click(startButton());
  const dialog = within(await confirmation("OpenRouter"));
  expect(
    dialog.getByText(
      "Posts of up to 4,120 authors will be sent to OpenRouter, a third party. OpenRouter and the company that runs the model may store them or use them for training.",
    ),
  ).toBeTruthy();
  expect(
    await dialog.findByText(/charges your own account there.*\$2\.00 in and \$10\.00 out/),
  ).toBeTruthy();
  await userEvent.click(dialog.getByRole("button", { name: "Cancel" }));
  await confirmationClosed();
  expect(posted(requests)).toHaveLength(0);
  expect(screen.getByRole("combobox", { name: "LLM" }).textContent).toBe(PAID_MODEL);

  await userEvent.click(startButton());
  await userEvent.click(await screen.findByRole("button", { name: "Send and start run" }));

  await waitFor(() => expect(posted(requests)).toHaveLength(1));
  expect(await posted(requests)[0].json()).toMatchObject({
    provider: "openrouter",
    model: "maker/quartz-30b:v1",
  });
});

test("a provider that is down hides only the price, and the run can start", async () => {
  const requests = await openDialog({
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
  await confirmationClosed();
  expect(screen.getByText("Too many runs.")).toBeTruthy();
  expect(posted(requests)).toHaveLength(1);
});

test("a local model starts at once, with nothing to confirm", async () => {
  const requests = await openDialog({ [START]: { status: 201, body: succeeded } });
  await fillForm();

  await userEvent.click(startButton());

  expect(await screen.findByRole("heading", { name: "Run progress" })).toBeTruthy();
  expect(screen.queryByRole("dialog", { name: /^Send posts/ })).toBeNull();
  expect(posted(requests)).toHaveLength(1);
});

test("what the user confirmed is what is sent, also when the model list reloads", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let isListed = true;
  const requests = await openDialog({
    // The local model is not ready, so the list refreshes by itself.
    "GET /api/questionnaires/models": () => ({
      status: 200,
      body: [
        { ...localModel, unavailable_code: "not_ready", unavailable_reason: "Missing." },
        ...(isListed ? [groqModel] : []),
      ],
    }),
    [START]: { status: 201, body: succeeded },
  });
  await fillForm();
  await choose("LLM", "GPT-OSS 120B · Groq · free up to a daily limit, or paid");
  await userEvent.click(startButton());
  const dialog = within(await confirmation("Groq"));

  isListed = false;
  await act(() => vi.advanceTimersByTimeAsync(5_000));

  expect(dialog.getByText(/^Posts of up to 4,120 authors/)).toBeTruthy();
  await userEvent.click(dialog.getByRole("button", { name: "Send and start run" }));
  await waitFor(() => expect(posted(requests)).toHaveLength(1));
  expect(await posted(requests)[0].clone().json()).toEqual({
    questionnaire_id: "big_five_demo",
    dataset_id: 2,
    provider: "groq",
    model: "openai/gpt-oss-120b",
    reasoning: "low",
    text_per_author: "standard",
    posts_per_author: 20,
    min_words: 30,
  });
});

test("a model without the user's key can't be chosen, and links to where to add it", async () => {
  await openDialog(withModels(localModel, lockedModel));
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
  await openDialog(withModels(notReady, groqModel));
  await fillForm();

  expect(screen.getByRole("combobox", { name: "LLM" }).textContent).toBe(
    "Llama 3.1 8B (local) · not ready",
  );
  expect(startButton().disabled).toBe(true);
});

test("a run can't start while every model needs a key", async () => {
  await openDialog(withModels(lockedModel));
  await fillForm();

  expect(startButton().disabled).toBe(true);
  expect(screen.queryByText(/This page checks again/)).toBeNull();
});

test("a run can't start until its model is ready, and the form notices when it is", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let reason: string | null = "The model is still downloading.";
  await openDialog({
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
  });
  await fillForm();
  expect(screen.getByText(/The model is still downloading\./)).toBeTruthy();
  expect(startButton().disabled).toBe(true);

  reason = null;
  await act(() => vi.advanceTimersByTimeAsync(5_000));

  await waitFor(() => expect(startButton().disabled).toBe(false));
  expect(screen.queryByText(/The model is still downloading\./)).toBeNull();
});

test("a feature that stops being ready while the dialog is open says so in it", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let ready = true;
  await openDialog({
    "GET /api/features": () => ({
      status: 200,
      body: [{ key: "questionnaires", ready, reason: ready ? null : "The setup failed." }],
    }),
  });
  await fillForm();

  ready = false;
  act(() => {
    window.dispatchEvent(new Event("offline"));
    window.dispatchEvent(new Event("online"));
  });

  expect(
    await within(screen.getByRole("dialog")).findByText(
      "New runs can't start yet. The setup failed.",
    ),
  ).toBeTruthy();
  expect(startButton().disabled).toBe(true);
});

test("a model that is not ready can't be chosen, and the first ready one is", async () => {
  const other = { ...localModel, model: "qwen", label: "Qwen (local)" };
  await openDialog({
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

test("a run can require more words per author, up to the API's limit", async () => {
  const requests = await openDialog({ [START]: { status: 201, body: succeeded } });
  await fillForm();
  const words = screen.getByLabelText("Minimum words per author");

  await userEvent.clear(words);
  await userEvent.type(words, "1001");
  expect(screen.getByText("Enter a whole number from 1 to 1,000.")).toBeTruthy();
  expect(startButton().disabled).toBe(true);

  await userEvent.clear(words);
  await userEvent.type(words, "100");
  await userEvent.click(startButton());
  expect(await startedRuns(requests)).toMatchObject([{ min_words: 100 }]);
});

test("posts per author must be a whole number up to the API's limit", async () => {
  await openDialog();
  const posts = await screen.findByLabelText("Posts per author");
  await fillForm();

  await userEvent.clear(posts);
  await userEvent.type(posts, "500");

  expect(screen.getByText("Enter a whole number from 1 to 80.")).toBeTruthy();
  expect(startButton().disabled).toBe(true);
});

const FLEXIBLE = "GPT-OSS 120B (paid) · OpenRouter · paid";
const LOCAL = "Llama 3.1 8B (local)";

/** The options of a field, as the researcher sees them. */
async function optionsIn(field: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: field }));
  const options = screen.getAllByRole("option").map((option) => option.textContent);
  await userEvent.keyboard("{Escape}");
  return options;
}

const postsField = () => screen.getByLabelText("Posts per author");

test("a run sends the chosen reasoning and text, and long text allows more posts", async () => {
  const requests = await openDialog({
    ...withModels(localModel, flexibleModel),
    [START]: { status: 201, body: succeeded },
  });
  await fillForm();
  await choose("LLM", FLEXIBLE);

  expect(await optionsIn("Reasoning")).toEqual(["Low", "Medium", "High"]);
  expect(await optionsIn("Text per author")).toEqual(["Standard", "Long"]);
  expect(
    screen.getByText(/costs more and takes longer, and is not known to give better/),
  ).toBeTruthy();
  await userEvent.clear(postsField());
  await userEvent.type(postsField(), "300");
  expect(screen.getByText("Enter a whole number from 1 to 80.")).toBeTruthy();

  await choose("Reasoning", "High");
  await choose("Text per author", "Long");
  expect(screen.queryByText(/^Enter a whole number/)).toBeNull();
  await userEvent.click(startButton());
  await userEvent.click(await screen.findByRole("button", { name: "Send and start run" }));

  expect(await startedRuns(requests)).toMatchObject([
    { reasoning: "high", text_per_author: "long", posts_per_author: 300 },
  ]);
});

test("the estimate follows the reasoning and the text", async () => {
  await openDialog(withModels(localModel, flexibleModel));
  await fillForm();
  expect(summaryValue("Tokens")).not.toContain("reasoning");

  await choose("LLM", FLEXIBLE);
  expect(summaryValue("Tokens")).toMatch(/ out, plus reasoning$/);
  expect(screen.getByText(/together are limited to 4,096 tokens per request/)).toBeTruthy();
  expect(summaryValue("Text per author")).toBe(
    "Up to about 12,000 English or 6,000 Hebrew characters",
  );

  await choose("Reasoning", "High");
  await choose("Text per author", "Long");
  expect(screen.getByText(/together are limited to 16,384 tokens per request/)).toBeTruthy();
  expect(summaryValue("Text per author")).toBe(
    "Up to about 48,000 English or 24,000 Hebrew characters",
  );
});

test("another model drops the choices it does not offer, and checks the posts again", async () => {
  const requests = await openDialog({
    ...withModels(localModel, flexibleModel),
    [START]: { status: 201, body: succeeded },
  });
  await fillForm();
  await choose("LLM", FLEXIBLE);
  await choose("Reasoning", "High");
  await choose("Text per author", "Long");
  await userEvent.clear(postsField());
  await userEvent.type(postsField(), "81");

  await choose("LLM", LOCAL);

  expect(screen.queryByRole("combobox", { name: "Reasoning" })).toBeNull();
  expect(screen.queryByRole("combobox", { name: "Text per author" })).toBeNull();
  expect(screen.getByText(/^Reasoning: Model's default\. Text per author: Standard/)).toBeTruthy();
  expect(screen.getByText("Enter a whole number from 1 to 80.")).toBeTruthy();
  expect(startButton().disabled).toBe(true);

  await userEvent.type(postsField(), "{Backspace}");
  await userEvent.click(startButton());
  const [sent] = await startedRuns(requests);
  expect(sent).toMatchObject({ text_per_author: "standard", posts_per_author: 8 });
  expect(sent).not.toHaveProperty("reasoning");
});

test("a model that does not take low starts on its own default", async () => {
  const highOnly = {
    ...flexibleModel,
    reasoning_levels: [{ level: "high", max_reply_tokens: 16384 }],
  };
  const requests = await openDialog({
    ...withModels(localModel, highOnly),
    [START]: { status: 201, body: succeeded },
  });
  await fillForm();
  await choose("LLM", FLEXIBLE);

  expect(await optionsIn("Reasoning")).toEqual(["Model's default", "High"]);
  await userEvent.click(startButton());
  await userEvent.click(await screen.findByRole("button", { name: "Send and start run" }));
  expect((await startedRuns(requests))[0]).not.toHaveProperty("reasoning");
});

test("choices that could not be read are not shown as missing, and reasoning still counts", async () => {
  await openDialog(
    withModels(localModel, { ...flexibleModel, reasoning_levels: null, text_sizes: ["standard"] }),
  );
  await fillForm();
  await choose("LLM", FLEXIBLE);

  expect(
    screen.getByText(
      /^Text per author: Standard, .* could not be read now, so the run uses the defaults\.$/,
    ),
  ).toBeTruthy();
  expect(screen.queryByText(/Model's default|offers no other choice/)).toBeNull();
  expect(summaryValue("Tokens")).toMatch(/ out, plus any reasoning$/);
  expect(startButton().disabled).toBe(false);
});

test("an outside model without levels may still reason, and the estimate says so", async () => {
  await openDialog(withModels(localModel, { ...flexibleModel, reasoning_levels: [] }));
  await fillForm();
  await choose("LLM", FLEXIBLE);

  expect(screen.getByText(/^Reasoning: Model's default\. This model offers no other/)).toBeTruthy();
  expect(summaryValue("Tokens")).toMatch(/ out, plus any reasoning$/);
  expect(screen.getByText(/^This model may also reason\. Those tokens come on top/)).toBeTruthy();
});

test("a model with only low says so without a field, and the run names it", async () => {
  const requests = await openDialog({
    ...withModels(localModel, groqModel),
    [START]: { status: 201, body: succeeded },
  });
  await fillForm();
  await choose("LLM", "GPT-OSS 120B · Groq · free up to a daily limit, or paid");

  expect(screen.getByText(/^Reasoning: Low\. Text per author: Standard/)).toBeTruthy();
  await userEvent.click(startButton());
  await userEvent.click(await screen.findByRole("button", { name: "Send and start run" }));
  expect(await startedRuns(requests)).toMatchObject([{ reasoning: "low" }]);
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
  await authorsCounted(String(count));
}

/** Chooses the model once the list shows what is left. */
async function chooseReported(option: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: "LLM" }));
  await userEvent.click(await screen.findByRole("option", { name: option }));
}

test("the list and the chosen model show how many requests are really left", async () => {
  const requests = await openDialog({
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
  await openDialog({ ...withModels(freeModel), ...usageRoute(freeModel, {}) });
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
  await authorsCounted("37");
  expect(screen.queryByText(/^This run needs up to/)).toBeNull();
});

test("a used-up limit says so and names the same model at other providers", async () => {
  const openRouterModel = { ...lockedModel, unavailable_code: null, unavailable_reason: null };
  await openDialog({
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
  await openDialog({
    ...withModels(groqModel),
    ...usageRoute(groqModel, { limit: 500_000, remaining: 499_000 }, true),
  });
  await fillForm();
  await chooseReported("GPT-OSS 120B · Groq · paid · 499,000 of 500,000 left today");

  expect(screen.getByText(/Your Groq account is on a paid plan/)).toBeTruthy();
  expect(screen.queryByText(/will not finish in one day/)).toBeNull();
});

test("the documented tokens still warn when only the requests are reported", async () => {
  await openDialog({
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
  await openDialog(withModels(localModel, freeModel, groqModel), () => {
    const answerNow = vi.mocked(fetch).getMockImplementation();
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const { pathname } = new URL((input as Request).url);
      if (pathname === "/api/llm-keys/openrouter/usage") {
        await new Promise<void>((resolve) => (answer = resolve));
      }
      return answerNow!(input, init);
    });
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
  await openDialog({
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
  await openDialog({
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
  await openDialog({
    ...withModels(openRouterGptOss),
    ...usageRoute(openRouterGptOss, { unit: "usd", limit: 20, remaining: 0, resets_at }),
  });
  await chooseReported("GPT-OSS 120B · OpenRouter · paid · none left");

  const warning = screen.getByText(/^Nothing is left for this model/).textContent;
  expect(warning).toContain(advice);
  expect(warning).not.toContain("when the limit is back");
});

test("a warning on a number from an earlier reply says when it was read", async () => {
  await openDialog({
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
