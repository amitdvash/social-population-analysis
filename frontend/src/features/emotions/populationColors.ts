import type { BarPattern, LineDash } from "../../design-system";
import { POPULATION_COLORS } from "../../design-system/theme";
import type { DatasetOut } from "../../shared/datasets";
import { populationSeries } from "../../shared/populations";

/** The dataset's named populations by name, as the run dialogs list them. */
export function datasetPopulations(report: DatasetOut["report"]): string[] {
  return Object.keys(report.population_counts ?? {}).sort((first, second) =>
    first.localeCompare(second),
  );
}

export type PopulationStyle = {
  label: string;
  color: string;
  dash: LineDash;
  pattern: BarPattern;
};

const DASHES: LineDash[] = ["solid", "dashed", "dotted", "dashdot"];
const PATTERNS: BarPattern[] = ["solid", "stripes", "dots", "crosshatch"];
// Styles no named population has, so the authors without one stand apart.
const UNASSIGNED_STYLE = { dash: "longdash", pattern: "horizontal" } as const;

/**
 * A population's label, colour, line dash and bar pattern on a chart. They follow the
 * population's place among the dataset's, not the run's, so they are the same in every run of
 * the dataset, on both tabs and in figures. Past the last colour the colours start again with
 * the next dash and pattern, so no two populations look alike and none is without a style.
 */
export function stablePopulationSeries(
  population: string | null,
  datasetOrder: string[],
  hasPopulations: boolean,
): PopulationStyle {
  if (!hasPopulations) {
    return { ...populationSeries(null, 0, false), dash: "solid", pattern: "solid" };
  }
  if (population === null) return { ...populationSeries(null, 0, true), ...UNASSIGNED_STYLE };
  // Always found: a dataset never changes after upload, and its population_counts are counted
  // from the same authors table the run's populations come from.
  const index = datasetOrder.indexOf(population);
  const colors = POPULATION_COLORS.length;
  const style = (index + Math.floor(index / colors)) % DASHES.length;
  return {
    ...populationSeries(population, index % colors, true),
    dash: DASHES[style],
    pattern: PATTERNS[style],
  };
}
