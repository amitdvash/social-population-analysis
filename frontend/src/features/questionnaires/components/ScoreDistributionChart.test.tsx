import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../../design-system/theme";
import { ScoreDistributionChart } from "./ScoreDistributionChart";

function renderChart() {
  render(
    <ThemeProvider theme={theme}>
      <ScoreDistributionChart
        populations={["Doctors", "Nurses"]}
        bands={[
          { band: "Minimal (0–4)", shares: [38, 27] },
          { band: "Mild (5–9)", shares: [31, 33] },
        ]}
      />
    </ThemeProvider>,
  );
}

test("reads out each band's share per population", () => {
  renderChart();

  expect(
    screen.getByRole("listitem", { name: "Minimal (0–4): Doctors 38%, Nurses 27%" }),
  ).toBeTruthy();
});

test("the bars are 40 px wide only from md up, so on a phone the chart fits its card", () => {
  renderChart();

  // jsdom doesn't apply media queries, so check the rules the chart ships with.
  const css = Array.from(document.querySelectorAll("style"))
    .map((style) => style.textContent)
    .join("");
  expect(css).toMatch(/@media \(min-width:900px\)\{[^}]*width:40px/);
  const outsideMediaQueries = css.replace(/@media[^{]+\{[^{}]*\{[^}]*\}\}/g, "");
  expect(outsideMediaQueries).not.toMatch(/width:40px/);
});
