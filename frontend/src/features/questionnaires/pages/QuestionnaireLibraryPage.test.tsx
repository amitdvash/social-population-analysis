import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { listQuestionnaires, type Questionnaire } from "../api";
import { QuestionnaireLibraryPage } from "./QuestionnaireLibraryPage";

vi.mock("../api");

const phq9: Questionnaire = {
  id: 1,
  name: "PHQ-9",
  measures: "Depression",
  items: ["a", "b"],
  scale_min: 0,
  scale_max: 3,
  is_public: true,
  added_by: "Noa Tal",
  is_mine: false,
};
const draft: Questionnaire = {
  ...phq9,
  id: 2,
  name: "Burnout screener (draft)",
  is_public: false,
  is_mine: true,
};

test("lists the library and filters it by Public and Mine", async () => {
  vi.mocked(listQuestionnaires).mockResolvedValue([phq9, draft]);
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter>
          <QuestionnaireLibraryPage />
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );

  expect(await screen.findByRole("gridcell", { name: "PHQ-9" })).toBeTruthy();
  expect(screen.getAllByRole("gridcell", { name: "0–3" })).toHaveLength(2);

  await userEvent.click(screen.getByRole("tab", { name: "Public" }));
  expect(screen.queryByRole("gridcell", { name: "Burnout screener (draft)" })).toBeNull();

  await userEvent.click(screen.getByRole("tab", { name: "Mine" }));
  expect(screen.getByRole("gridcell", { name: "Burnout screener (draft)" })).toBeTruthy();
  expect(screen.queryByRole("gridcell", { name: "PHQ-9" })).toBeNull();
});
