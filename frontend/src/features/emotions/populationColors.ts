import { POPULATION_COLORS } from "../../design-system/theme";
import type { DatasetOut } from "../../shared/datasets";
import { populationSeries } from "../../shared/populations";

/** The dataset's named populations by name, as the run dialogs list them. */
export function datasetPopulations(report: DatasetOut["report"]): string[] {
  return Object.keys(report.population_counts ?? {}).sort((first, second) =>
    first.localeCompare(second),
  );
}

/**
 * A population's label and colour on a chart. The colour follows the population's place among
 * the dataset's, not the run's, so it is the same in every run of the dataset and on both tabs.
 * Past the last colour they start again, so no series is ever without one.
 */
export function stablePopulationSeries(
  population: string | null,
  datasetOrder: string[],
  hasPopulations: boolean,
): { label: string; color: string } {
  const index = population === null ? 0 : datasetOrder.indexOf(population);
  return populationSeries(population, index % POPULATION_COLORS.length, hasPopulations);
}
