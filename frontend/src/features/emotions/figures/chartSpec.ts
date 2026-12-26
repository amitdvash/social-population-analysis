import { barAxisTop, tickFormatFor, type BarPattern, type LineDash } from "../../../design-system";

/** How a population looks on a chart: its colour, and its dash or pattern, as on screen. */
export type SeriesLook = { label: string; color: string; dash?: LineDash; pattern?: BarPattern };

/** One line or one group of bars of a chart: a population, with a value per category. */
export type SpecSeries = SeriesLook & {
  /** One per category; null is a gap in a line, or no bar. */
  values: (number | null)[];
  /** One per category, said after the value in a tooltip, e.g. "412 authors". */
  notes?: string[];
};

/**
 * What one chart draws, built once and given both to the chart on screen and to a figure, so
 * the two show the same values on the same axis.
 */
export type ChartSpec = {
  kind: "line" | "bar";
  /** Which chart it is among those shown, e.g. a score's key. */
  key: string;
  /** e.g. "Joy". */
  title: string;
  /** The labels under the axis, e.g. "9 Dec". */
  categories: string[];
  /** Each category in full, e.g. "Dec 2026 · partial". */
  categoryTitles: string[];
  series: SpecSeries[];
  min: number;
  max: number;
};

/** A figure of one or more charts, stacked, with what a reader needs to read them. */
export type Figure = {
  charts: ChartSpec[];
  /** One entry per population, for the whole figure. */
  legend: SeriesLook[];
  /** Under the legend, e.g. that each post counts once; null for none. */
  subtitle: string;
  /** Small print under the charts, e.g. which periods are partial. */
  notes: string[];
  /** The run, its data and its rules, in one line; null when the researcher leaves it out. */
  details: string | null;
};

// LineChart writes every value and tick with two decimals.
const twoDecimals = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** A score as the charts write it in a tooltip: two decimals. */
export const formatScore = (value: number) => twoDecimals.format(value);

/**
 * The top of the axis from 0 that BarChart draws for the `shown` of `all` its series: like
 * BarChart, it rounds to whole numbers only when every series, hidden ones too, is whole.
 */
export function seriesAxisTop(shown: SpecSeries[], all: SpecSeries[] = shown): number {
  const wholeNumbers = all.every((item) =>
    item.values.every((value) => value === null || Number.isInteger(value)),
  );
  return barAxisTop(highestValue(shown, 0), 0, wholeNumbers);
}

/** The chart's three ticks, top to bottom, written as the chart on screen writes them. */
export function chartTicks(spec: ChartSpec): { value: number; label: string }[] {
  const values = [spec.max, (spec.max + spec.min) / 2, spec.min];
  const format = spec.kind === "line" ? twoDecimals : tickFormatFor(values);
  return values.map((value) => ({ value, label: format.format(value) }));
}

/** The highest value of any series, or `min` when there is none. */
export function highestValue(series: SpecSeries[], min: number): number {
  // A loop, not Math.max(...values): years of days can hold more values than a call takes.
  return series.reduce(
    (most, item) =>
      item.values.reduce<number>((itemMost, value) => Math.max(itemMost, value ?? min), most),
    min,
  );
}
