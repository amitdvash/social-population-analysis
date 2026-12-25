import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { choicesRoutes, dataset, localModel, succeeded } from "../testData";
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

test("says whether the chosen model sends posts out", async () => {
  const outside = {
    ...localModel,
    provider: "openai",
    model: "gpt",
    label: "GPT (outside)",
    sends_posts_out: true,
  };
  renderPage({ "GET /api/questionnaires/models": { status: 200, body: [localModel, outside] } });
  expect(
    await screen.findByText("Author posts are not sent to any outside service for this run."),
  ).toBeTruthy();

  await choose("LLM", "GPT (outside)");

  expect(screen.getByText(/will be sent to an outside service/)).toBeTruthy();
});

test("a run can't start until its model is ready, and the form notices when it is", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let reason: string | null = "The model is still downloading.";
  renderPage({
    "GET /api/questionnaires/models": () => ({
      status: 200,
      body: [{ ...localModel, unavailable_reason: reason }],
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
      body: [{ ...localModel, unavailable_reason: "Missing." }, other],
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
