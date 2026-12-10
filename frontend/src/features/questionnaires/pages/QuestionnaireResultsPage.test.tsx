import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { getQuestionnaireResults, type QuestionnaireResults } from "../api";
import { QuestionnaireResultsPage } from "./QuestionnaireResultsPage";

vi.mock("../api");

const evenSplit = [
  [60, 40],
  [50, 50],
];

const results: QuestionnaireResults = {
  run_id: 12,
  questionnaire: "PHQ-9",
  dataset_name: "covid_healthcare_workers",
  llm: "free",
  prompt_version: "v3",
  finished_at: "2026-12-02T16:00:00Z",
  authors_scored: 4102,
  authors_total: 4120,
  not_enough_data: 18,
  populations: [
    { name: "Doctors", authors: 2310, mean_score: 7.4, band: "mild" },
    { name: "Nurses", authors: 1792, mean_score: 9.1, band: "mild" },
  ],
  distribution: [{ band: "Minimal (0–4)", shares: [38, 27] }],
  answer_labels: ["Not at all", "Several days"],
  items: ["First item", "Second item", "Third item", "Fourth item"].map((text) => ({
    text,
    shares: evenSplit,
  })),
  authors: [{ author_id: "u_30418", population: "Nurses", score: 14, band: "Moderate" }],
  parameters: [{ label: "Prompt version", value: "v3" }],
};

function renderPage() {
  vi.mocked(getQuestionnaireResults).mockResolvedValue(results);
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires/12"]}>
          <Routes>
            <Route
              path="projects/:projectId/questionnaires/:runId"
              element={<QuestionnaireResultsPage />}
            />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

test("shows the scores per population, with the first items' answers", async () => {
  renderPage();

  expect(
    await screen.findByRole("heading", { level: 1, name: "PHQ-9 · covid_healthcare_workers" }),
  ).toBeTruthy();
  expect(getQuestionnaireResults).toHaveBeenCalledWith(1, 12);
  expect(screen.getByText("Run #12 · free model · prompt v3 · finished 2 Dec 2026")).toBeTruthy();
  expect(screen.getByText("7.4")).toBeTruthy();
  expect(
    screen.getByRole("listitem", { name: "Minimal (0–4): Doctors 38%, Nurses 27%" }),
  ).toBeTruthy();
  expect(screen.getByText("3. Third item")).toBeTruthy();
  expect(screen.queryByText("4. Fourth item")).toBeNull();
});

test("the tabs show every item, the authors and the run's parameters", async () => {
  renderPage();
  await screen.findByRole("heading", { level: 1 });

  await userEvent.click(screen.getByRole("tab", { name: "Per item" }));
  expect(screen.getByText("4. Fourth item")).toBeTruthy();

  await userEvent.click(screen.getByRole("tab", { name: "Authors" }));
  expect(screen.getByRole("gridcell", { name: "u_30418" })).toBeTruthy();

  await userEvent.click(screen.getByRole("tab", { name: "Run details" }));
  expect(screen.getByRole("link", { name: "Open the run's log" }).getAttribute("href")).toBe(
    "/projects/1/runs/12",
  );
});

test("Export CSV downloads one row per author", async () => {
  const createObjectURL = vi.fn<(blob: Blob) => string>(() => "blob:results");
  URL.createObjectURL = createObjectURL;
  URL.revokeObjectURL = vi.fn();
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  renderPage();

  await userEvent.click(await screen.findByRole("button", { name: "Export CSV" }));

  expect(click).toHaveBeenCalled();
  expect(await createObjectURL.mock.calls[0][0].text()).toBe(
    "author_id,population,score,severity\nu_30418,Nurses,14,Moderate",
  );
});
