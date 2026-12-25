import type { GridColDef } from "@mui/x-data-grid";

import { POPULATION_COLORS, tokens } from "../design-system/theme";

export const NO_POPULATION = "No population";
export const ALL_AUTHORS = "All authors";

/**
 * The colour of a population on a chart. `index` counts the named populations, in a fixed
 * order, so each keeps its colour; null, the authors without a population, is neutral.
 */
export function populationColor(population: string | null, index: number): string {
  return population === null ? tokens.color.unassignedPopulation : POPULATION_COLORS[index];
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

/**
 * An authors table's Population column, or no column in a dataset without populations,
 * where every row would say the same while the charts say "All authors".
 */
export function populationColumns<Row extends { population: string | null }>(
  hasPopulations: boolean,
): GridColDef<Row>[] {
  if (!hasPopulations) return [];
  return [
    {
      field: "population",
      headerName: "Population",
      width: 140,
      valueGetter: (population: string | null) => population ?? NO_POPULATION,
    },
  ];
}
