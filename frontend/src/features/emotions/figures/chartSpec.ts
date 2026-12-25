/** One line or one group of bars of a chart: a population, with a value per category. */
export type SpecSeries = {
  label: string;
  color: string;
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
  legend: { label: string; color: string }[];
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

// Copies of BarChart's private roundAxisMax and tickFormatFor, for scores: the figure's bar axis
// must be the screen's. They go once the design system exports those two, an export still
// waiting for approval.
const MAX_TICK_DECIMALS = 6;

/** The top of the axis from 0 that BarChart draws for these series, all of them shown. */
export function barAxisTop(series: SpecSeries[]): number {
  const tallest = highestValue(series, 0);
  const wholeNumbers = series.every((item) =>
    item.values.every((value) => value === null || Number.isInteger(value)),
  );
  const unit = tallest > 0 ? 10 ** Math.floor(Math.log10(tallest)) / 10 : 0.5;
  const step = 2 * (wholeNumbers ? Math.max(1, unit) : unit);
  return Math.max(step, Math.ceil(tallest / step) * step);
}

function barTickFormat(ticks: number[]): Intl.NumberFormat {
  const isWritten = (tick: number, decimals: number) => {
    const scaled = tick * 10 ** decimals;
    return Math.abs(scaled - Math.round(scaled)) < 1e-6;
  };
  let decimals = 1;
  while (decimals < MAX_TICK_DECIMALS && !ticks.every((tick) => isWritten(tick, decimals))) {
    decimals += 1;
  }
  return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: decimals });
}

/** The chart's three ticks, top to bottom, written as the chart on screen writes them. */
export function chartTicks(spec: ChartSpec): { value: number; label: string }[] {
  const values = [spec.max, (spec.max + spec.min) / 2, spec.min];
  const format = spec.kind === "line" ? twoDecimals : barTickFormat(values);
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
