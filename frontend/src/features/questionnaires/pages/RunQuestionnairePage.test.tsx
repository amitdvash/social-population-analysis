import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import * as api from "../api";
import { RunQuestionnairePage } from "./RunQuestionnairePage";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    listQuestionnaires: vi.fn(),
    listRunDatasets: vi.fn(),
    estimateCost: vi.fn(),
    startQuestionnaireRun: vi.fn(),
  };
});

const phq9: api.Questionnaire = {
  id: 1,
  name: "PHQ-9",
  measures: "Depression",
  items: Array.from({ length: 9 }, (_, index) => `Item ${index + 1}`),
  scale_min: 0,
  scale_max: 3,
  is_public: true,
  added_by: "Noa Tal",
  is_mine: false,
};
const dataset: api.RunDataset = {
  id: 2,
  name: "covid_healthcare_workers",
  authors: 4120,
  populations: [{ name: "Doctors", authors: 2310 }],
};

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires/new"]}>
          <Routes>
            <Route
              path="projects/:projectId/questionnaires/new"
              element={<RunQuestionnairePage />}
            />
            <Route
              path="projects/:projectId/questionnaires"
              element={<h1>Questionnaire runs</h1>}
            />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

async function choose(field: string, option: string) {
  await userEvent.click(screen.getByRole("combobox", { name: field }));
  await userEvent.click(screen.getByRole("option", { name: option }));
}

async function fillForm() {
  await choose("Questionnaire", "PHQ-9 · Depression (9 items, 0–3)");
  await choose("Dataset", "covid_healthcare_workers · 4,120 authors");
}

const summaryValue = (label: string) =>
  screen.getByText(label, { selector: "dt" }).nextElementSibling?.textContent;

const startButton = () => screen.getByRole("button", { name: "Start run" }) as HTMLButtonElement;

beforeEach(() => {
  vi.mocked(api.listQuestionnaires).mockReset().mockResolvedValue([phq9]);
  vi.mocked(api.listRunDatasets).mockReset().mockResolvedValue([dataset]);
  vi.mocked(api.estimateCost).mockReset();
  vi.mocked(api.startQuestionnaireRun).mockReset().mockResolvedValue(15);
});

test("the summary follows the chosen authors and posts per author", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Questionnaire" });
  expect(startButton().disabled).toBe(true);

  await fillForm();
  expect(summaryValue("Posts sent")).toBe("82,400 (20 per author)");
  expect(summaryValue("Estimated time")).toBe("About 6 hours");

  await choose("Authors to score", "Doctors only (2,310)");
  expect(summaryValue("Authors")).toBe("2,310");
});

test("a free run starts right away and goes back to the questionnaire runs", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Questionnaire" });
  await fillForm();

  await userEvent.click(startButton());

  expect(api.startQuestionnaireRun).toHaveBeenCalledWith(1, {
    questionnaireId: 1,
    datasetId: 2,
    authors: "all",
    postsPerAuthor: 20,
    llm: "free",
  });
  expect(await screen.findByRole("heading", { name: "Questionnaire runs" })).toBeTruthy();
});

test("a paid run shows the estimated cost first; Change settings goes back to the form", async () => {
  vi.mocked(api.estimateCost).mockResolvedValue({
    posts_sent: 82400,
    input_tokens: 9_064_000,
    cost_usd: 14.2,
  });
  renderPage();
  await screen.findByRole("combobox", { name: "Questionnaire" });
  await fillForm();
  await choose("LLM", "Paid · my OpenRouter account");

  await userEvent.click(startButton());
  const dialog = await screen.findByRole("dialog", { name: "Estimated cost" });
  expect(within(dialog).getByText("About 9.1 million")).toBeTruthy();
  expect(within(dialog).getByText("About $14.20")).toBeTruthy();
  await userEvent.click(within(dialog).getByRole("button", { name: "Change settings" }));

  expect(api.startQuestionnaireRun).not.toHaveBeenCalled();
});

test("Start paid run starts the run after the estimate", async () => {
  vi.mocked(api.estimateCost).mockResolvedValue({
    posts_sent: 82400,
    input_tokens: 9_064_000,
    cost_usd: 14.2,
  });
  renderPage();
  await screen.findByRole("combobox", { name: "Questionnaire" });
  await fillForm();
  await choose("LLM", "Paid · my OpenRouter account");
  await userEvent.click(startButton());

  await userEvent.click(await screen.findByRole("button", { name: "Start paid run" }));

  expect(vi.mocked(api.startQuestionnaireRun).mock.calls[0][1].llm).toBe("paid");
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
