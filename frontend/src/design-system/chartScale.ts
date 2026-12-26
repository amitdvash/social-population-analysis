// Scale helpers of BarChart and LineChart, exported so a chart drawn elsewhere, e.g. a figure
// for a paper, has the same axis and lines as the screen.

// Beyond this a tick is rounded: no axis these charts draw needs more.
const MAX_TICK_DECIMALS = 6;

/**
 * Rounds up so the middle tick is a round number too: 1,310 -> 1,400, 65,000 -> 66,000.
 * Counts get whole ticks: 7 authors -> 8 / 4 / 0, never 7 / 3.5 / 0.
 */
export function roundAxisMax(value: number, wholeNumbers: boolean): number {
  const unit = value > 0 ? 10 ** Math.floor(Math.log10(value)) / 10 : 0.5;
  const step = 2 * (wholeNumbers ? Math.max(1, unit) : unit);
  return Math.max(step, Math.ceil(value / step) * step);
}

/**
 * The top of BarChart's axis for bars up to `tallest` from `min`. Rounded from min, so an
 * axis starting at 1 never ends at 1 too.
 */
export function barAxisTop(tallest: number, min: number, wholeNumbers: boolean): number {
  return min + roundAxisMax(tallest - min, wholeNumbers);
}

/**
 * Writes the ticks with as many decimals as the most precise of them needs, at least one, so
 * a fitted axis of small scores reads 0.014 / 0.007 / 0, never 0.01 / 0.01 / 0.
 */
export function tickFormatFor(ticks: number[]): Intl.NumberFormat {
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

/** The SVG path of a line through `values`, broken wherever a value is null. */
export function linePath(
  values: (number | null)[],
  xOf: (index: number) => number,
  yOf: (value: number) => number,
): string {
  return values
    .map((value, index) => {
      if (value === null) return "";
      const command = (values[index - 1] ?? null) === null ? "M" : "L";
      return `${command}${xOf(index)} ${yOf(value)}`;
    })
    .join("");
}

/** The points with no value on either side, which a line can't show, so they are dots. */
export const lonePoints = (values: (number | null)[]) =>
  values.flatMap((value, index) =>
    value !== null && (values[index - 1] ?? null) === null && (values[index + 1] ?? null) === null
      ? [index]
      : [],
  );

/**
 * The series a chart with this legend shows: the ticked ones, or all of them when every one
 * is unticked, e.g. after another dataset brings only series that were unticked.
 */
export function shownSeries<T extends { label: string }>(
  series: T[],
  hidden: ReadonlySet<string>,
): T[] {
  const ticked = series.filter((item) => !hidden.has(item.label));
  return ticked.length > 0 ? ticked : series;
}
