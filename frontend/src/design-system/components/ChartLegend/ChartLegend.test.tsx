import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { ChartLegend } from "./ChartLegend";

test("lists each series by name", () => {
  render(
    <ChartLegend
      series={[
        { label: "Doctors", color: "orange" },
        { label: "Nurses", color: "grey" },
      ]}
    />,
  );

  expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "Doctors",
    "Nurses",
  ]);
});

test("with a toggle, each series is a box ticked while it is shown", () => {
  render(
    <ThemeProvider theme={theme}>
      <ChartLegend
        series={[
          { label: "Doctors", color: "orange" },
          { label: "Nurses", color: "grey" },
        ]}
        toggle={{ hidden: new Set(["Nurses"]), onChange: vi.fn() }}
      />
    </ThemeProvider>,
  );

  const doctors = screen.getByRole<HTMLInputElement>("checkbox", { name: "Doctors" });
  expect(doctors.checked).toBe(true);
  // Doctors is the only series left, so its box can't be unticked.
  expect(doctors.disabled).toBe(true);
  expect(screen.getByRole<HTMLInputElement>("checkbox", { name: "Nurses" }).checked).toBe(false);
});

test("a series with a dash gets a line swatch, one with a pattern a patterned swatch", () => {
  render(
    <ChartLegend
      series={[
        { label: "Doctors", color: "orange", dash: "dotted" },
        { label: "Nurses", color: "grey", pattern: "dots" },
        { label: "Others", color: "blue" },
      ]}
    />,
  );

  expect(
    document.querySelector('[data-swatch-dash="dotted"] line')?.getAttribute("stroke-dasharray"),
  ).toBe("0.1 4");
  expect(document.querySelector('[data-swatch-pattern="dots"]')).toBeTruthy();
  expect(document.querySelectorAll("[data-swatch-dash], [data-swatch-pattern]")).toHaveLength(2);
});
