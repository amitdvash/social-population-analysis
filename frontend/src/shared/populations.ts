import { POPULATION_COLORS, tokens } from "../design-system/theme";

export const NO_POPULATION = "No population";

/**
 * The colour of a population on a chart. `index` counts the named populations, in a fixed
 * order, so each keeps its colour; null, the authors without a population, is neutral.
 */
export function populationColor(population: string | null, index: number): string {
  return population === null ? tokens.color.surfaceSecondary : POPULATION_COLORS[index];
}
