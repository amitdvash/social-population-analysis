import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";

import { theme } from "../../design-system/theme";
import { mockElementWidths } from "../../shared/mockElementWidths";
import { expectAccessible } from "../../test/expectAccessible";
import { KitPage } from "./KitPage";

// LineChart measures itself, and jsdom has no ResizeObserver.
beforeEach(() => {
  mockElementWidths(() => 0);
});

test("renders every component under its Figma name", () => {
  render(
    <ThemeProvider theme={theme}>
      <KitPage />
    </ThemeProvider>,
  );

  for (const name of [
    "color/accent-dark",
    "Variant=Danger, State=Loading",
    "Status=Done with skipped",
    "Type=Error",
    "Dropdown (SelectField)",
    "Dropdown · multiple (MultiSelectField) · not in the kit yet",
    "Text input · Type=Date (DateField) · not in the kit yet",
    "Checkbox (CheckboxField)",
    "File upload (FileUpload)",
    "Card · Type=Stat (StatCard)",
    "Bar chart (BarChart) · not in the kit yet",
    "Line chart (LineChart) · not in the kit yet",
    "Dialog (FormDialog)",
    "Toast (useToast)",
  ]) {
    // Type=Error is both a State and a Toast.
    expect(screen.getAllByText(name).length).toBeGreaterThan(0);
  }
  expect(screen.getByRole("heading", { level: 1, name: "UI kit" })).toBeTruthy();
});

test("every component in the gallery passes the accessibility check", async () => {
  const { container } = render(
    <ThemeProvider theme={theme}>
      <KitPage />
    </ThemeProvider>,
  );

  await expectAccessible(container);
});
