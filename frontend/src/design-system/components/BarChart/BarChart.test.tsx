import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { mockElementWidths } from "../../../shared/mockElementWidths";
import { theme } from "../../theme";
import { BarChart, type BarChartProps } from "./BarChart";

function renderChart(props: Omit<BarChartProps, "label">) {
  render(
    <ThemeProvider theme={theme}>
      <BarChart label="Chart" {...props} />
    </ThemeProvider>,
  );
}

beforeEach(() => {
  mockElementWidths(() => 0);
});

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

test("an axis of counts has whole numbers, so 7 authors give 8 / 4 / 0", () => {
  renderChart({
    categories: ["employees", "students"],
    series: [{ label: "Authors", color: "grey", values: [6, 7] }],
  });

  expect(screen.getByText("8")).toBeTruthy();
  expect(screen.getByText("4")).toBeTruthy();
  expect(screen.queryByText("3.5")).toBeNull();
});

test("an axis of fractions keeps its decimals", () => {
  renderChart({
    categories: ["Openness", "Neuroticism"],
    series: [{ label: "All authors", color: "grey", values: [1.5, 3.42] }],
  });

  expect(screen.getByText("3.6")).toBeTruthy();
  expect(screen.getByText("1.8")).toBeTruthy();
  // A score's value stays in the tooltip, not on its bar.
  expect(screen.queryByText("3.42")).toBeNull();
});

test.each([
  [0.13, ["0.14", "0.07", "0"]],
  [0.013, ["0.014", "0.007", "0"]],
  [0.05, ["0.05", "0.025", "0"]],
])("an axis of small scores, the highest %s, writes each tick exactly", (highest, ticks) => {
  renderChart({
    categories: ["Joy", "Fear"],
    series: [{ label: "All authors", color: "grey", values: [highest, highest / 3] }],
  });

  for (const tick of ticks) expect(screen.getByText(tick)).toBeTruthy();
});

test("a chart with a few bars writes each value on its bar", () => {
  renderChart({
    categories: ["1–10", "11–50"],
    series: [{ label: "Authors", color: "grey", values: [620, 1310] }],
  });

  expect(screen.getByText("620")).toBeTruthy();
  expect(screen.getByText("1,310")).toBeTruthy();
});

test("a chart with more than 12 bars leaves the values to the tooltip", () => {
  const categories = Array.from({ length: 13 }, (_, index) => `Month ${index + 1}`);
  renderChart({
    categories,
    series: [{ label: "Posts", color: "grey", values: categories.map((_, index) => index + 1) }],
  });

  expect(screen.queryByText("13")).toBeNull();
});

const populations = {
  categories: ["Mar", "Apr"],
  series: [
    { label: "employees", color: "orange", values: [31, 23] },
    { label: "students", color: "grey", values: [33, 24] },
  ],
  layout: "stacked" as const,
};

test("unticking a population hides its bars and fits the axis to the rest", async () => {
  renderChart(populations);
  expect(bars()).toEqual(["Mar: employees 31, students 33", "Apr: employees 23, students 24"]);

  await userEvent.click(screen.getByRole("checkbox", { name: "employees" }));

  expect(bars()).toEqual(["Mar: students 33", "Apr: students 24"]);
  expect(screen.getByText("34")).toBeTruthy();
});

test("the last population shown can't be unticked, so the chart is never empty", async () => {
  renderChart(populations);
  const students = screen.getByRole<HTMLInputElement>("checkbox", { name: "students" });

  await userEvent.click(screen.getByRole("checkbox", { name: "employees" }));
  expect(students.disabled).toBe(true);

  await userEvent.click(screen.getByRole("checkbox", { name: "employees" }));
  expect(students.disabled).toBe(false);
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

const months = {
  categories: ["Jan", "Feb", "Mar", "Apr", "May", "Jun"],
  series: [{ label: "Posts", color: "grey", values: [1, 2, 3, 4, 5, 6] }],
};

/** The least width of the box that holds the columns and the grid lines behind them. */
const plotAreaMinWidth = () =>
  getComputedStyle(document.querySelector("[data-plot-area]") as HTMLElement).minWidth;

/** How far each turned label under the axis is turned, in degrees. */
const angles = () =>
  Array.from(document.querySelectorAll("[data-rotated]")).map((axisLabel) =>
    axisLabel.getAttribute("data-rotated"),
  );

/** The labels under the axis that can be seen; the others are hidden so they don't collide. */
const shownLabels = () =>
  Array.from(document.querySelectorAll("[data-axis-label]"))
    .filter((axisLabel) => getComputedStyle(axisLabel).visibility !== "hidden")
    .map((axisLabel) => axisLabel.textContent);

test("labels too wide for their columns go under every few columns, so they don't collide", () => {
  // 6 columns in 120 px are 20 px apart, and a 50 px label needs 3 of them.
  mockElementWidths((element) => (element.hasAttribute("data-axis-label") ? 50 : 120));
  renderChart(months);

  expect(shownLabels()).toEqual(["Jan", "Apr"]);
});

test("columns too narrow for their labels leave the values to the tooltip", () => {
  mockElementWidths((element) => (element.hasAttribute("data-axis-label") ? 50 : 120));
  renderChart(months);

  // 5 is a bar's value; the axis reads 6 / 3 / 0.
  expect(screen.queryByText("5")).toBeNull();
});

test("labels that fit their columns all show", () => {
  mockElementWidths((element) => (element.hasAttribute("data-axis-label") ? 15 : 120));
  renderChart(months);

  expect(shownLabels()).toEqual(months.categories);
});

test("a chart that isn't laid out shows every label until it is", () => {
  renderChart(months);

  expect(shownLabels()).toEqual(months.categories);
});

test("a missing value is read out as missing, not as the lowest value", () => {
  renderChart({
    categories: ["Openness"],
    series: [
      { label: "Doctors", color: "blue", values: [null] },
      { label: "Nurses", color: "green", values: [3] },
    ],
    min: 1,
    max: 5,
  });

  expect(bars()).toEqual(["Openness: Doctors no value, Nurses 3"]);
});

test("a missing count has no value on its bar, and the axis keeps whole numbers", () => {
  renderChart({
    categories: ["employees", "students"],
    series: [{ label: "Authors", color: "grey", values: [null, 7] }],
  });

  expect(screen.getByText("7")).toBeTruthy();
  expect(screen.queryByText("3.5")).toBeNull();
  // The only 0 is the axis, not a bar.
  expect(screen.getAllByText("0")).toHaveLength(1);
});

test("a stacked bar adds up the values it has, and shows none if all are missing", () => {
  renderChart({
    categories: ["Mar", "Apr"],
    series: [
      { label: "employees", color: "orange", values: [null, null] },
      { label: "students", color: "grey", values: [33, null] },
    ],
    layout: "stacked",
  });

  expect(screen.getByText("33")).toBeTruthy();
  expect(screen.getAllByText("0")).toHaveLength(1);
});

test("a series with a pattern draws it on its bars and its legend swatch; others stay plain", () => {
  renderChart({
    categories: ["Fear"],
    series: [
      { label: "Doctors", color: "blue", values: [0.2], pattern: "stripes" },
      { label: "Nurses", color: "green", values: [0.3] },
    ],
  });

  expect(document.querySelectorAll('[data-pattern="stripes"]')).toHaveLength(1);
  expect(document.querySelectorAll("[data-pattern]")).toHaveLength(1);
  expect(document.querySelector('[data-swatch-pattern="stripes"]')).toBeTruthy();
});

test("a value format writes the tooltip's values, e.g. scores with two decimals", () => {
  renderChart({
    categories: ["Joy"],
    series: [
      { label: "Doctors", color: "blue", values: [0.4235] },
      { label: "Nurses", color: "green", values: [null] },
    ],
    valueFormat: (value) => value.toFixed(2),
  });

  expect(bars()).toEqual(["Joy: Doctors 0.42, Nurses no value"]);
});

test("rotating labels turns all of them 45° when they don't fit, instead of leaving some out", () => {
  // Columns 50 px apart: too close for 50 px labels side by side, far enough when rotated.
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 50 : 300));
  renderChart({ ...months, rotateLabels: true });

  expect(shownLabels()).toEqual(months.categories);
  expect(angles()).toEqual(["45", "45", "45", "45", "45", "45"]);
});

test("rotating labels leaves labels that fit level", () => {
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 15 : 120));
  renderChart({ ...months, rotateLabels: true });

  expect(shownLabels()).toEqual(months.categories);
  expect(document.querySelector("[data-rotated]")).toBeNull();
});

test("without rotating labels there is nothing rotated and nothing measured twice", () => {
  mockElementWidths((element) => (element.hasAttribute("data-axis-label") ? 50 : 120));
  renderChart(months);

  expect(document.querySelector("[data-rotated]")).toBeNull();
  expect(document.querySelector("[data-axis-probe]")).toBeNull();
});

test("a page can hold the hidden series: the chart shows what it is given and reports changes", async () => {
  const onHiddenChange = vi.fn();
  renderChart({ ...populations, hidden: new Set(["employees"]), onHiddenChange });
  expect(bars()).toEqual(["Mar: students 33", "Apr: students 24"]);

  await userEvent.click(screen.getByRole("checkbox", { name: "employees" }));

  expect(onHiddenChange).toHaveBeenCalledWith(new Set());
  // The page didn't change the set, so the chart still hides employees.
  expect(bars()).toEqual(["Mar: students 33", "Apr: students 24"]);
});

const emotions = {
  categories: Array.from({ length: 27 }, (_, index) => `Emotion ${index + 1}`),
  series: [{ label: "Score", color: "grey", values: Array.from({ length: 27 }, () => 0.5) }],
};

test("27 labels in a 768 px window stand upright, every one shown", () => {
  // About 600 px of plot: columns 22 px apart put labels turned 45° 16 px apart, too close
  // for a 16 px line and its gap, but upright they are the full 22 px apart.
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 60 : 594));
  renderChart({ ...emotions, rotateLabels: true });

  expect(shownLabels()).toEqual(emotions.categories);
  expect(new Set(angles())).toEqual(new Set(["90"]));
  // Room enough, so nothing scrolls, and nothing clips a label.
  expect(plotAreaMinWidth()).toBe("auto");
});

test("columns too narrow even for upright labels make room by scrolling sideways", () => {
  // 10 px apart, half what an upright line and its gap need.
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 60 : 270));
  renderChart({ ...emotions, rotateLabels: true });

  expect(shownLabels()).toEqual(emotions.categories);
  expect(new Set(angles())).toEqual(new Set(["90"]));
  // A 16 px line and a 4 px gap per column.
  expect(plotAreaMinWidth()).toBe("540px");
  // The grid lines are in that box with the columns, so they run under every column.
  const area = document.querySelector("[data-plot-area]") as HTMLElement;
  expect(area.lastElementChild).toBe(screen.getByRole("list", { name: "Chart" }));
  expect(area.childElementCount).toBeGreaterThan(1);
});

test("without rotating labels the columns share the width, however narrow", () => {
  renderChart(emotions);

  expect(plotAreaMinWidth()).toBe("auto");
});
