import { expect, test } from "vitest";

import {
  barAxisTop,
  linePath,
  lonePoints,
  roundAxisMax,
  shownSeries,
  tickFormatFor,
} from "./chartScale";

test("an axis top rounds up so the middle tick is round too; counts get whole ticks", () => {
  expect(roundAxisMax(1310, true)).toBe(1400);
  expect(roundAxisMax(7, true)).toBe(8);
  expect(roundAxisMax(0.37, false)).toBeCloseTo(0.38, 12);
  expect(barAxisTop(4.3, 1, false)).toBeCloseTo(4.4, 12);
});

test("ticks show as many decimals as the most precise needs", () => {
  const format = tickFormatFor([0.014, 0.007, 0]);
  expect([0.014, 0.007, 0].map((tick) => format.format(tick))).toEqual(["0.014", "0.007", "0"]);
});

test("a line breaks at a gap, and a point alone is a dot", () => {
  const values = [1, 2, null, 3, null];
  expect(
    linePath(
      values,
      (index) => index,
      (value) => value,
    ),
  ).toBe("M0 1L1 2M3 3");
  expect(lonePoints(values)).toEqual([3]);
});

test("the series shown are the ticked ones, or all when every one is unticked", () => {
  const series = [{ label: "A" }, { label: "B" }];
  expect(shownSeries(series, new Set(["A"]))).toEqual([{ label: "B" }]);
  expect(shownSeries(series, new Set(["A", "B"]))).toEqual(series);
});
