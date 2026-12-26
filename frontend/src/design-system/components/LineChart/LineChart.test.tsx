import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";

import { mockElementWidths } from "../../../shared/mockElementWidths";
import { theme } from "../../theme";
import { LineChart, type LineChartProps } from "./LineChart";

const PLOT_WIDTH = 600;
const LABEL_WIDTH = 30;

function renderChart(props: Partial<LineChartProps> = {}) {
  render(
    <ThemeProvider theme={theme}>
      <LineChart
        label="Fear"
        categories={["9 Dec", "10 Dec", "11 Dec"]}
        categoryTitles={["9 Dec 2026", "10 Dec 2026", "11 Dec 2026"]}
        series={[
          {
            label: "Doctors",
            color: "blue",
            values: [0.1, 0.2, 0.3],
            notes: ["2 authors", "1 author", "3 authors"],
          },
          {
            label: "Nurses",
            color: "green",
            values: [0.25, null, 0.15],
            notes: ["4 authors", "no posts", "5 authors"],
          },
        ]}
        min={0}
        max={0.3}
        {...props}
      />
    </ThemeProvider>,
  );
}

beforeEach(() => {
  mockElementWidths((element) =>
    element.hasAttribute("data-axis-probe") ? LABEL_WIDTH : PLOT_WIDTH,
  );
});

const pathOf = (series: string) =>
  document.querySelector(`[data-series="${series}"] path`)?.getAttribute("d") ?? "";
/** Each "M" starts a stretch of line; a gap starts a new one. */
const stretches = (path: string) => path.split("M").filter(Boolean).length;
const chart = () => screen.getByRole("img", { name: /^Fear/ });

test("draws a line per series, broken where a value is missing", () => {
  renderChart();

  expect(document.querySelectorAll("[data-series]")).toHaveLength(2);
  expect(stretches(pathOf("Doctors"))).toBe(1);
  // 0.25, a gap, then 0.15: two points with nothing to join, so two dots and no line.
  expect(pathOf("Nurses")).not.toContain("L");
  expect(document.querySelectorAll('[data-series="Nurses"] [data-lone-point]')).toHaveLength(2);
});

test("a gap between two stretches of line breaks it in two", () => {
  renderChart({
    categories: ["a", "b", "c", "d", "e"],
    categoryTitles: undefined,
    series: [{ label: "Doctors", color: "blue", values: [0.1, 0.2, null, 0.2, 0.1] }],
  });

  expect(stretches(pathOf("Doctors"))).toBe(2);
  expect(document.querySelectorAll("[data-lone-point]")).toHaveLength(0);
});

test("a single period is drawn as a dot", () => {
  renderChart({
    categories: ["Mar 2026"],
    categoryTitles: undefined,
    series: [{ label: "Doctors", color: "blue", values: [0.2] }],
  });

  expect(document.querySelectorAll("[data-lone-point]")).toHaveLength(1);
  expect(screen.getByRole("img", { name: "Fear: Doctors, Mar 2026" })).toBeTruthy();
});

test("screen readers hear what it shows, for whom and over which periods", () => {
  renderChart();

  expect(chart().getAttribute("aria-label")).toBe(
    "Fear: Doctors, Nurses, 9 Dec 2026 to 11 Dec 2026",
  );
});

test("three ticks with two decimals: the top, the middle and the bottom", () => {
  renderChart();

  expect(screen.getByText("0.30")).toBeTruthy();
  expect(screen.getByText("0.15")).toBeTruthy();
  expect(screen.getByText("0.00")).toBeTruthy();
});

test("the arrow keys walk the periods and show each one's values; Escape hides them", async () => {
  renderChart();

  chart().focus();
  fireEvent.keyDown(chart(), { key: "ArrowRight" });
  fireEvent.keyDown(chart(), { key: "ArrowRight" });

  const tooltip = await screen.findByRole("tooltip");
  expect(tooltip.textContent).toContain("10 Dec 2026");
  expect(tooltip.textContent).toContain("Doctors: 0.20 · 1 author");
  expect(tooltip.textContent).toContain("Nurses: no posts");
  expect(document.querySelector("[data-guide]")).toBeTruthy();
  // Only Doctors has a value to highlight.
  expect(document.querySelectorAll("[data-active-point]")).toHaveLength(1);
  expect(screen.getByText("10 Dec 2026. Doctors: 0.20 · 1 author. Nurses: no posts")).toBeTruthy();

  fireEvent.keyDown(chart(), { key: "Escape" });
  expect(document.querySelector("[data-guide]")).toBeNull();
});

test("the pointer shows the nearest period", async () => {
  Element.prototype.getBoundingClientRect = () => ({ width: PLOT_WIDTH, left: 0 }) as DOMRect;
  renderChart();

  fireEvent.pointerMove(chart(), { clientX: PLOT_WIDTH - 10 });

  expect((await screen.findByRole("tooltip")).textContent).toContain("11 Dec 2026");
  // A screen reader isn't sent every period the mouse passes.
  expect(screen.queryByText(/^11 Dec 2026\./)).toBeNull();
  fireEvent.pointerLeave(chart(), { pointerType: "mouse" });
  expect(document.querySelector("[data-guide]")).toBeNull();
});

test("a tap keeps its tooltip when the finger lifts, until the chart loses focus", async () => {
  Element.prototype.getBoundingClientRect = () => ({ width: PLOT_WIDTH, left: 0 }) as DOMRect;
  renderChart();

  fireEvent.pointerDown(chart(), { clientX: 10, pointerType: "touch" });
  fireEvent.pointerLeave(chart(), { pointerType: "touch" });

  expect((await screen.findByRole("tooltip")).textContent).toContain("9 Dec 2026");
  fireEvent.blur(chart());
  expect(document.querySelector("[data-guide]")).toBeNull();
});

const shownLabels = () =>
  Array.from(document.querySelectorAll("[data-axis-label]")).map((label) => label.textContent);

test("labels too wide for their points go under every few, so they never overlap", () => {
  // 6 points 20 px apart (112 px, less 6 px at each end), and a 20 px label needs 2 of them.
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 20 : 112));
  renderChart({
    categories: ["Jan", "Feb", "Mar", "Apr", "May", "Jun"],
    categoryTitles: undefined,
    series: [{ label: "Doctors", color: "blue", values: [1, 2, 3, 4, 5, 6] }],
    max: undefined,
  });

  expect(shownLabels()).toEqual(["Jan", "Mar", "May"]);
});

test("labels stay evenly spaced when the first and last are moved inside the plot", () => {
  // 13 points 25 px apart, 40 px labels. Every other point would fit if each label sat on its
  // point, but "a" is moved 14 px right, to 0-40 px, and "m" 14 px left, to 272-312 px, so
  // every third point leaves room for them.
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 312));
  const categories = "abcdefghijklm".split("");
  renderChart({
    categories,
    categoryTitles: undefined,
    series: [{ label: "Doctors", color: "blue", values: categories.map((_, index) => index) }],
    max: undefined,
  });

  expect(shownLabels()).toEqual(["a", "d", "g", "j", "m"]);
});

test("when both of two labels are moved inside the plot and would overlap, the first stays", () => {
  // 2 points 68 px apart, 40 px labels: "a" is moved right to 0-40 px and "b" left to 40-80 px.
  mockElementWidths((element) => (element.hasAttribute("data-axis-probe") ? 40 : 80));
  renderChart({
    categories: ["a", "b"],
    categoryTitles: undefined,
    series: [{ label: "Doctors", color: "blue", values: [1, 2] }],
    max: undefined,
  });

  expect(shownLabels()).toEqual(["a"]);
});

test("a series with a dash draws its line dashed; without one the line is solid", () => {
  renderChart({
    series: [
      { label: "Doctors", color: "blue", values: [0.1, 0.2, 0.3], dash: "dashed" },
      { label: "Nurses", color: "green", values: [0.2, 0.1, 0.2] },
    ],
  });

  const dashOf = (series: string) =>
    document.querySelector(`[data-series="${series}"] path`)?.getAttribute("stroke-dasharray");
  expect(dashOf("Doctors")).toBe("6 4");
  expect(dashOf("Nurses")).toBeNull();
});
