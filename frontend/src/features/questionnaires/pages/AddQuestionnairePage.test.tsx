import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { createQuestionnaire } from "../api";
import { AddQuestionnairePage } from "./AddQuestionnairePage";

vi.mock("../api");

test("saves the name, items, scale and rule, then goes back to the library", async () => {
  render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={["/projects/1/questionnaires/library/new"]}>
        <Routes>
          <Route
            path="projects/:projectId/questionnaires/library/new"
            element={<AddQuestionnairePage />}
          />
          <Route path="projects/:projectId/questionnaires/library" element={<h1>Library</h1>} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  );
  const save = screen.getByRole("button", { name: "Save questionnaire" }) as HTMLButtonElement;
  expect(save.disabled).toBe(true);

  await userEvent.type(screen.getByLabelText("Name"), "GAD-2");
  await userEvent.type(screen.getByLabelText("What it measures"), "Anxiety");
  await userEvent.type(screen.getByLabelText("Item 1"), "Feeling nervous");
  await userEvent.click(screen.getByRole("button", { name: "+ Add item" }));
  await userEvent.type(screen.getByLabelText("Item 4"), "Worrying");
  expect(screen.getByRole("combobox", { name: "Scoring rule" }).textContent).toBe(
    "Sum of all items (0–6)",
  );
  await userEvent.click(save);

  expect(createQuestionnaire).toHaveBeenCalledWith({
    name: "GAD-2",
    measures: "Anxiety",
    items: ["Feeling nervous", "Worrying"],
    scale_min: 0,
    scale_max: 3,
    scale_labels: "Not at all … Nearly every day",
    scoring_rule: "sum",
    is_public: true,
  });
  expect(await screen.findByRole("heading", { name: "Library" })).toBeTruthy();
});
