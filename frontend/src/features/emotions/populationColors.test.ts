import { expect, test } from "vitest";

import { POPULATION_COLORS, tokens } from "../../design-system/theme";
import { stablePopulationSeries } from "./populationColors";

const ORDER = ["A1", "B2", "C3", "D4", "E5", "F6", "G7", "H8"];

test("each population has its own colour, dash and pattern by its place in the dataset", () => {
  const styles = ORDER.map((name) => stablePopulationSeries(name, ORDER, true));

  expect(styles.slice(0, 4).map((style) => style.color)).toEqual([...POPULATION_COLORS]);
  const looks = styles.map((style) => `${style.color} ${style.dash} ${style.pattern}`);
  expect(new Set(looks).size).toBe(ORDER.length);
  // Past four the colours start again, with another dash and pattern.
  expect(styles[4].color).toBe(styles[0].color);
  expect(styles[4].dash).not.toBe(styles[0].dash);
  expect(styles[4].pattern).not.toBe(styles[0].pattern);
});

test("a run of some of the populations draws each as in a run of all of them", () => {
  const all = ORDER.map((name) => stablePopulationSeries(name, ORDER, true));

  expect(stablePopulationSeries("C3", ORDER, true)).toEqual(all[2]);
  expect(stablePopulationSeries("H8", ORDER, true)).toEqual(all[7]);
});

test("the authors without a population have a style of their own", () => {
  const unassigned = stablePopulationSeries(null, ORDER, true);
  const named = ORDER.map((name) => stablePopulationSeries(name, ORDER, true));

  expect(unassigned).toEqual({
    label: "No population",
    color: tokens.color.unassignedPopulation,
    dash: "longdash",
    pattern: "horizontal",
  });
  expect(named.some((style) => style.dash === "longdash" || style.pattern === "horizontal")).toBe(
    false,
  );
});

test("in a dataset without populations every author is All authors, in the accent colour", () => {
  expect(stablePopulationSeries(null, [], false)).toEqual({
    label: "All authors",
    color: tokens.color.accent,
    dash: "solid",
    pattern: "solid",
  });
});
