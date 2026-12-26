import { expect, test } from "vitest";

import { tokens } from "../../../design-system/theme";
import { seriesAxisTop, chartTicks, type ChartSpec, type SpecSeries } from "./chartSpec";

const series = (...values: (number | null)[]): SpecSeries => ({
  label: "A",
  color: tokens.color.text,
  values,
});

test.each([
  [[0.2, 0.4, 0.1], 0.4],
  [[0.37], 0.38],
  [[0.07, null], 0.07],
  [[0.0123], 0.014],
  [[3, 7], 8],
])("bars of %j end the axis at %d, as BarChart does", (values, top) => {
  expect(seriesAxisTop([series(...values)])).toBeCloseTo(top, 12);
});

const spec = (kind: ChartSpec["kind"], max: number): ChartSpec => ({
  kind,
  key: "k",
  title: "Fear",
  categories: [],
  categoryTitles: [],
  series: [],
  min: 0,
  max,
});

test("a line chart's ticks have two decimals, as LineChart writes them", () => {
  expect(chartTicks(spec("line", 0.4)).map((tick) => tick.label)).toEqual(["0.40", "0.20", "0.00"]);
});

test("a bar chart's ticks have as few decimals as they need, as BarChart writes them", () => {
  expect(chartTicks(spec("bar", 0.4)).map((tick) => tick.label)).toEqual(["0.4", "0.2", "0"]);
  expect(chartTicks(spec("bar", 0.014)).map((tick) => tick.label)).toEqual(["0.014", "0.007", "0"]);
});

test("hidden series still decide whether the axis is of whole numbers, as on screen", () => {
  const zeros = series(0, null);
  const scores = series(0.23);

  // On screen the shown zeros keep the fractional axis of all the series: 1, not 2.
  expect(seriesAxisTop([zeros], [zeros, scores])).toBeCloseTo(1, 12);
  expect(seriesAxisTop([zeros])).toBe(2);
});
