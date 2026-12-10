import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import * as api from "../api";
import { EmotionsPage } from "./EmotionsPage";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    listEmotionDatasets: vi.fn(),
    getEmotions: vi.fn(),
    startEmotionRun: vi.fn(),
  };
});

const covid: api.EmotionDataset = {
  id: 2,
  name: "covid_healthcare_workers",
  posts: 812430,
  comparisons: ["Doctors vs Nurses"],
};
const pandora: api.EmotionDataset = { id: 1, name: "pandora_v1", posts: 3104552, comparisons: [] };

const results: api.EmotionResults = {
  posts_analysed: 812430,
  authors: 4120,
  authors_note: "2,310 doctors · 1,810 nurses",
  model: "GoEmotions",
  model_note: "27 emotions + neutral",
  populations: ["Doctors", "Nurses"],
  emotions: [{ emotion: "Fear", shares: [6.1, 7.4] }],
  authors_scores: [
    { author_id: "u_10577", population: "Doctors", fear: 0.18, sadness: 0.09 },
    { author_id: "u_30418", population: "Nurses", fear: 0.21, sadness: 0.17 },
  ],
};

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/emotions"]}>
          <Routes>
            <Route path="projects/:projectId/emotions" element={<EmotionsPage />} />
            <Route path="projects/:projectId/runs" element={<h1>Runs</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  vi.mocked(api.listEmotionDatasets).mockReset().mockResolvedValue([covid, pandora]);
  vi.mocked(api.getEmotions)
    .mockReset()
    .mockImplementation(async (_projectId, datasetId) => (datasetId === 2 ? results : null));
  vi.mocked(api.startEmotionRun).mockReset();
});

test("shows the first dataset's emotions per population and its authors sorted by fear", async () => {
  renderPage();

  expect(
    await screen.findByRole("listitem", { name: "Fear: Doctors 6.1%, Nurses 7.4%" }),
  ).toBeTruthy();
  expect(screen.getByText("812,430")).toBeTruthy();
  const rows = screen.getAllByRole("row").slice(1);
  expect(within(rows[0]).getByText("u_30418")).toBeTruthy();
});

test("a dataset without emotion scores offers to run the analysis", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Dataset" });

  await userEvent.click(screen.getByRole("combobox", { name: "Dataset" }));
  await userEvent.click(screen.getByRole("option", { name: "pandora_v1" }));

  expect(await screen.findByText("No emotion scores for this dataset yet")).toBeTruthy();
});

test("Run emotion analysis starts a run on the chosen dataset and opens Runs", async () => {
  renderPage();
  await screen.findByRole("combobox", { name: "Dataset" });

  await userEvent.click(screen.getByRole("button", { name: "Run emotion analysis" }));
  const dialog = screen.getByRole("dialog", { name: "Run emotion analysis" });
  expect(within(dialog).getByText(/Posts do not leave the server/)).toBeTruthy();
  await userEvent.click(within(dialog).getByRole("button", { name: "Start run" }));

  expect(api.startEmotionRun).toHaveBeenCalledWith(1, 2, "goemotions");
  expect(await screen.findByRole("heading", { name: "Runs" })).toBeTruthy();
});
