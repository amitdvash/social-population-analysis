import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../theme";
import { SectionCard } from "./SectionCard";

test("is a section headed by its title, with the description and content", () => {
  render(
    <ThemeProvider theme={theme}>
      <SectionCard title="Recent runs" description="The last four runs.">
        <p>Table</p>
      </SectionCard>
    </ThemeProvider>,
  );

  expect(screen.getByRole("heading", { level: 2, name: "Recent runs" })).toBeTruthy();
  expect(screen.getByText("The last four runs.")).toBeTruthy();
  expect(screen.getByText("Table")).toBeTruthy();
});
