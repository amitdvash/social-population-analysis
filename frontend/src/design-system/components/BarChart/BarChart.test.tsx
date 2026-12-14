import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../theme";
import { BarChart, type BarChartProps } from "./BarChart";

function renderChart(props: Omit<BarChartProps, "label">) {
  render(
    <ThemeProvider theme={theme}>
      <BarChart label="Chart" {...props} />
    </ThemeProvider>,
  );
}

const bars = () =>
  within(screen.getByRole("list", { name: "Chart" }))
    .getAllByRole("listitem")
    .map((bar) => bar.getAttribute("aria-label"));

/** The height the first bar (or stack) of the first category gets, e.g. "50%". */
const firstBarHeight = () => {
  const plot = within(screen.getByRole("list", { name: "Chart" })).getAllByRole("listitem")[0]
    .firstElementChild;
  return getComputedStyle(plot?.firstElementChild as HTMLElement).height;
};

test("reads out each category's value per series, with a legend for the series", () => {
  renderChart({
    categories: ["Openness", "Neuroticism"],
    series: [
      { label: "Doctors", color: "blue", values: [3.42, 2.64] },
      { label: "Nurses", color: "green", values: [3.21, 3.05] },
    ],
    min: 1,
    max: 5,
  });

  expect(bars()).toEqual([
    "Openness: Doctors 3.42, Nurses 3.21",
    "Neuroticism: Doctors 2.64, Nurses 3.05",
  ]);
  expect(screen.getByText("Doctors")).toBeTruthy();
});

test("a single series has no legend and reads out just the value", () => {
  renderChart({
    categories: ["1–10", "11–50"],
    series: [{ label: "Authors", color: "grey", values: [620, 1310] }],
  });

  expect(bars()).toEqual(["1–10: 620", "11–50: 1,310"]);
  expect(screen.queryByText("Authors")).toBeNull();
});

test("the axis rounds up from the tallest bar to a round number", () => {
  renderChart({
    categories: ["1–10", "11–50"],
    series: [{ label: "Authors", color: "grey", values: [620, 1310] }],
  });

  expect(screen.getByText("1.4K")).toBeTruthy();
  expect(screen.getByText("700")).toBeTruthy();
});

test("bars start at min, so a 1–5 scale draws 3 at half height", () => {
  renderChart({
    categories: ["Openness"],
    series: [{ label: "All authors", color: "grey", values: [3] }],
    min: 1,
    max: 5,
  });

  expect(firstBarHeight()).toBe("50%");
});

test("an axis from min with no max still has room above it", () => {
  renderChart({
    categories: ["Openness"],
    series: [{ label: "All authors", color: "grey", values: [1] }],
    min: 1,
  });

  expect(firstBarHeight()).toBe("0%");
});

test("a stacked bar is as tall as its series together and reads out each one", () => {
  renderChart({
    categories: ["Jan 2020"],
    series: [
      { label: "Doctors", color: "blue", values: [30] },
      { label: "Nurses", color: "green", values: [20] },
    ],
    layout: "stacked",
    max: 100,
  });

  expect(bars()).toEqual(["Jan 2020: Doctors 30, Nurses 20"]);
  expect(firstBarHeight()).toBe("50%");
});

test("labelEvery writes only every n-th category under the axis", () => {
  renderChart({
    categories: ["Jan", "Feb", "Mar"],
    series: [{ label: "Posts", color: "grey", values: [1, 2, 3] }],
    labelEvery: 2,
  });

  expect(screen.getByText("Jan")).toBeTruthy();
  expect(screen.queryByText("Feb")).toBeNull();
  expect(screen.getByText("Mar")).toBeTruthy();
});
