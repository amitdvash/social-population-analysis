import { POPULATION_COLORS, tokens } from "../design-system/theme";

export const NO_POPULATION = "No population";
export const ALL_AUTHORS = "All authors";

/**
 * The colour of a population on a chart. `index` counts the named populations, in a fixed
 * order, so each keeps its colour; null, the authors without a population, is neutral.
 */
export function populationColor(population: string | null, index: number): string {
  return population === null ? tokens.color.surfaceSecondary : POPULATION_COLORS[index];
}

/**
 * A population's name on screen. In a dataset without populations its authors are one
 * group, "All authors"; "No population" is for the authors left out of the named ones.
 */
export function populationLabel(population: string | null, hasPopulations: boolean): string {
  if (!hasPopulations) return ALL_AUTHORS;
  return population ?? NO_POPULATION;
}

/** A population's label and colour on a chart; "All authors" takes the accent colour. */
export function populationSeries(
  population: string | null,
  index: number,
  hasPopulations: boolean,
): { label: string; color: string } {
  return {
    label: populationLabel(population, hasPopulations),
    color: hasPopulations ? populationColor(population, index) : tokens.color.accent,
  };
}
