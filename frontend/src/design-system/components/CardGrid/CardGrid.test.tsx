import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../theme";
import { CardGrid } from "./CardGrid";

test("shows its cards in order", () => {
  render(
    <ThemeProvider theme={theme}>
      <CardGrid columns="repeat(2, 1fr)">
        <p>Datasets</p>
        <p>Runs</p>
      </CardGrid>
    </ThemeProvider>,
  );

  expect(screen.getAllByText(/Datasets|Runs/).map((card) => card.textContent)).toEqual([
    "Datasets",
    "Runs",
  ]);
});
