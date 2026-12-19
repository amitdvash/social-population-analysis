import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { choicesRoutes, dataset, localModel, succeeded } from "../testData";
import { QuestionnaireRunsPage } from "./QuestionnaireRunsPage";
import { RunQuestionnairePage } from "./RunQuestionnairePage";

const START = "POST /api/projects/1/questionnaire-runs";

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

test("shows what the run would cost in each model", async () => {
  renderPage();
  await screen.findByLabelText("Posts per author");
  expect(summaryValue("Claude Haiku 5.5")).toBe("—");

  await fillForm();

  expect(summaryValue("Llama 3.1 8B (local)")).toBe("Free");
  expect(summaryValue("Claude Haiku 5.5")).toMatch(/^\$\d+\.\d\d$/);
});

test("OpenRouter opens its own models, but can't start a run yet", async () => {
  renderPage();
  await fillForm();
  expect(
    screen.getByText("Author posts are not sent to any outside service for this run."),
  ).toBeTruthy();
  expect(startButton().disabled).toBe(false);

  await choose("LLM", "Paid · OpenRouter (outside service)");
  await choose("Model", "GPT-4o mini");

  expect(screen.getByText(/OpenRouter isn't connected yet/)).toBeTruthy();
  expect(startButton().disabled).toBe(true);

  await choose("LLM", "Free · Ollama (local model)");

  expect(screen.getByRole("combobox", { name: "Model" }).textContent).toBe("Llama 3.1 8B (local)");
  expect(startButton().disabled).toBe(false);
});

test("the free models are those the API says keep posts in, from any provider", async () => {
  const otherLocal = { ...localModel, provider: "vllm", model: "qwen", label: "Qwen (local)" };
  const outside = {
    ...localModel,
    provider: "openai",
    model: "gpt",
    label: "GPT (outside)",
    sends_posts_out: true,
  };
  renderPage({
    "GET /api/questionnaires/models": { status: 200, body: [localModel, otherLocal, outside] },
  });

  await userEvent.click(await screen.findByRole("combobox", { name: "Model" }));

  expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual([
    "Llama 3.1 8B (local)",
    "Qwen (local)",
  ]);
});

test("posts per author must be a whole number from 1 to 200", async () => {
  renderPage();
  const posts = await screen.findByLabelText("Posts per author");
  await fillForm();

  await userEvent.clear(posts);
  await userEvent.type(posts, "500");

  expect(screen.getByText("Enter a whole number from 1 to 200.")).toBeTruthy();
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
