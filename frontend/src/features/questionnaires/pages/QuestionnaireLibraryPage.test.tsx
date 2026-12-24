import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test } from "vitest";

import { fakeApi } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { mockElementWidths } from "../../../shared/mockElementWidths";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { bigFive } from "../testData";
import { QuestionnaireLibraryPage } from "./QuestionnaireLibraryPage";

beforeEach(() => {
  mockElementWidths(() => 1200);
});

function renderPage(questionnaires: unknown[]) {
  fakeApi({ "GET /api/questionnaires": { status: 200, body: questionnaires } });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires/library"]}>
          <Routes>
            <Route
              path="projects/:projectId/questionnaires/library"
              element={<QuestionnaireLibraryPage />}
            />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

test("lists the questionnaires the API has, and offers no way to add one", async () => {
  renderPage([bigFive]);

  expect(await screen.findByRole("gridcell", { name: "Big Five" })).toBeTruthy();
  expect(screen.getByRole("gridcell", { name: "Extraversion, Openness" })).toBeTruthy();
  expect(screen.getByRole("gridcell", { name: "1–5" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: /add/i })).toBeNull();
  expect(screen.getByRole("link", { name: "Questionnaires" }).getAttribute("href")).toBe(
    "/projects/1/questionnaires",
  );
});

test("says when there are no questionnaires", async () => {
  renderPage([]);

  expect(await screen.findByText("No questionnaires yet")).toBeTruthy();
});
