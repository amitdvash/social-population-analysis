import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { listQuestionnaireRuns } from "../api";
import { QuestionnaireRunsPage } from "./QuestionnaireRunsPage";

vi.mock("../api");

test("lists the project's questionnaire runs with authors scored and status", async () => {
  vi.mocked(listQuestionnaireRuns).mockResolvedValue([
    {
      id: 12,
      questionnaire: "PHQ-9",
      measures: "Depression",
      dataset_name: "pandora_v1",
      authors_scored: 10251,
      authors_total: 10288,
      llm: "paid",
      status: "done",
      started_at: "2026-11-29T10:00:00Z",
    },
  ]);
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires"]}>
          <Routes>
            <Route path="projects/:projectId/questionnaires" element={<QuestionnaireRunsPage />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );

  const row = (await screen.findByRole("gridcell", { name: "PHQ-9 · Depression" })).closest(
    "[role=row]",
  ) as HTMLElement;
  expect(within(row).getByText("10,251 / 10,288")).toBeTruthy();
  expect(within(row).getByText("Paid")).toBeTruthy();
  expect(within(row).getByText("Done")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Run questionnaire" }).getAttribute("href")).toBe(
    "/projects/1/questionnaires/new",
  );
});
