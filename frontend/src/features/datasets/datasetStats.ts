import type { BarSeries } from "../../design-system";
import { POPULATION_COLORS, tokens } from "../../design-system/theme";
import type { DatasetStats, IngestionReport } from "./api";

type PostCountBucket = DatasetStats["posts_per_author"][number];

export const NO_POPULATION = "No population";

// Periods start on the 1st at 00:00 UTC; formatted in UTC so no timezone moves them back a month.
const monthFormat = new Intl.DateTimeFormat("en-GB", {
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const yearFormat = new Intl.DateTimeFormat("en-GB", { year: "numeric", timeZone: "UTC" });

/** "Jan 2020" for a month, "2020" for a year. */
export function formatPeriod(start: string, period: DatasetStats["period"]): string {
  return (period === "month" ? monthFormat : yearFormat).format(new Date(start));
}

/**
 * The dataset's populations in a fixed order, so each keeps its colour on every chart;
 * null, the authors without a population, comes last. Empty when no column was mapped.
 */
export function populationsOf(report: IngestionReport): (string | null)[] {
  if (report.population_counts === null) return [];
  const named = Object.keys(report.population_counts).sort();
  return report.authors_without_population ? [...named, null] : named;
}

function colorOf(population: string | null, index: number): string {
  return population === null ? tokens.color.surfaceSecondary : POPULATION_COLORS[index];
}

/** One series per population, or one neutral series when no population column was mapped. */
export function postsOverTimeSeries(stats: DatasetStats, report: IngestionReport): BarSeries[] {
  const periods = stats.posts_over_time;
  const populations = populationsOf(report);
  if (populations.length === 0) {
    return [
      {
        label: "Posts",
        color: tokens.color.accent,
        values: periods.map((item) =>
          item.posts_by_population.reduce((sum, entry) => sum + entry.posts, 0),
        ),
      },
    ];
  }
  return populations.map((population, index) => ({
    label: population ?? NO_POPULATION,
    color: colorOf(population, index),
    values: periods.map(
      (item) =>
        item.posts_by_population.find((entry) => entry.population === population)?.posts ?? 0,
    ),
  }));
}

/** The authors per population as bars in the population colours, or null with no column. */
export function authorsPerPopulation(
  report: IngestionReport,
): { categories: string[]; colors: string[]; values: number[] } | null {
  const populations = populationsOf(report);
  if (populations.length === 0) return null;
  return {
    categories: populations.map((population) => population ?? NO_POPULATION),
    colors: populations.map(colorOf),
    values: populations.map((population) =>
      population === null
        ? (report.authors_without_population ?? 0)
        : (report.population_counts?.[population] ?? 0),
    ),
  };
}

/** "0", "1–10" or "500+". */
export function formatBucket({ min_posts, max_posts }: PostCountBucket): string {
  if (max_posts === null) return `${min_posts - 1}+`;
  return min_posts === max_posts ? String(min_posts) : `${min_posts}–${max_posts}`;
}

/** How long the dataset spans, "24 months", and its dates, "Jan 2020 – Dec 2021". */
export function dateRange(stats: DatasetStats): { span: string; dates: string } {
  const periods = stats.posts_over_time;
  const first = formatPeriod(periods[0].start, stats.period);
  const last = formatPeriod(periods[periods.length - 1].start, stats.period);
  const unit = stats.period === "month" ? "month" : "year";
  const span = `${periods.length} ${periods.length === 1 ? unit : `${unit}s`}`;
  return { span, dates: first === last ? first : `${first} – ${last}` };
}
