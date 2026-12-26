import { expect, test } from "vitest";

import { POPULATION_COLORS, tokens } from "../design-system/theme";
import { populationLabel, populationSeries } from "./populations";

test("in a dataset without populations the authors are All authors, in the accent colour", () => {
  expect(populationSeries(null, 0, false)).toEqual({
    label: "All authors",
    color: tokens.color.accent,
  });
});

test("in a dataset with populations the authors left out are No population, in the unassigned grey", () => {
  expect(populationSeries(null, 2, true)).toEqual({
    label: "No population",
    color: tokens.color.unassignedPopulation,
  });
  expect(populationSeries("Nurses", 1, true)).toEqual({
    label: "Nurses",
    color: POPULATION_COLORS[1],
  });
  expect(populationLabel("Doctors", true)).toBe("Doctors");
});
