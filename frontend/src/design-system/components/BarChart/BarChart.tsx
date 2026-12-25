import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState } from "react";

import { formatCount } from "../../../shared/format";
import { tokens } from "../../theme";
import { ChartLegend } from "../ChartLegend/ChartLegend";

const PLOT_HEIGHT = 180;
const AXIS_WIDTH = 44;
// So a chart with few categories draws bars, not slabs.
const MAX_BAR_WIDTH = 40;
// The surface line between neighbouring bars and between stacked segments.
const BAR_GAP = "2px";
// The least space between two labels under the axis, about one space character.
const LABEL_GAP = 4;
// Up to this many bars each shows its value on top; more would crowd the chart.
const MAX_VALUE_LABELS = 12;

// Beyond this a tick is rounded: no axis this chart draws needs more.
const MAX_TICK_DECIMALS = 6;

export type BarSeries = {
  label: string;
  color: string;
  /** One value per category, in the order of `categories`; null is no value, and no bar. */
  values: (number | null)[];
};

export type BarChartProps = {
  /** What the chart shows, for screen readers, e.g. "Posts per month". */
  label: string;
  categories: string[];
  series: BarSeries[];
  /** Bars side by side, or one bar per category made of every series. */
  layout?: "grouped" | "stacked";
  /** Lowest value on the axis, e.g. 1 for a 1–5 answer scale. */
  min?: number;
  /** Highest value on the axis; by default a round number above the tallest bar. */
  max?: number;
  /** A colour per category instead of the series colour, e.g. one bar per population. */
  categoryColors?: string[];
};

type Bar = {
  key: string;
  value: number | null;
  segments: { key: string; color: string; weight: number }[];
};

/**
 * Rounds up so the middle tick is a round number too: 1,310 -> 1,400, 65,000 -> 66,000.
 * Counts get whole ticks: 7 authors -> 8 / 4 / 0, never 7 / 3.5 / 0.
 */
function roundAxisMax(value: number, wholeNumbers: boolean): number {
  const unit = value > 0 ? 10 ** Math.floor(Math.log10(value)) / 10 : 0.5;
  const step = 2 * (wholeNumbers ? Math.max(1, unit) : unit);
  return Math.max(step, Math.ceil(value / step) * step);
}

/**
 * Writes the ticks with as many decimals as the most precise of them needs, at least one, so
 * a fitted axis of small scores reads 0.014 / 0.007 / 0, never 0.01 / 0.01 / 0.
 */
function tickFormatFor(ticks: number[]): Intl.NumberFormat {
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

/** Bars on one axis that starts at `min` (0 by default), for one or more series. */
export function BarChart({
  label,
  categories,
  series,
  layout = "grouped",
  min = 0,
  max,
  categoryColors,
}: BarChartProps) {
  const listRef = useRef<HTMLDivElement>(null);
  // A label goes under every labelStep-th column: as often as labels fit side by side.
  const [labelStep, setLabelStep] = useState(1);
  // The series unticked in the legend.
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const labels = Array.from(list.querySelectorAll("[data-axis-label]"));
    const observer = new ResizeObserver(() => {
      const pitch = list.getBoundingClientRect().width / labels.length;
      const widest = Math.max(
        ...labels.map((axisLabel) => axisLabel.getBoundingClientRect().width),
      );
      // A chart that isn't laid out (display: none) is 0 px wide; it measures again when shown.
      if (pitch > 0) setLabelStep(Math.max(1, Math.ceil((widest + LABEL_GAP) / pitch)));
    });
    // The labels too, since they widen when the web font arrives.
    for (const element of [list, ...labels]) observer.observe(element);
    return () => observer.disconnect();
  }, [categories]);

  const ticked = series.filter((item) => !hidden.has(item.label));
  // Another dataset may bring only series that were unticked here; then they all show.
  const shown = ticked.length > 0 ? ticked : series;
  const bars: Bar[][] = categories.map((_, index) =>
    layout === "stacked"
      ? [
          {
            key: "stack",
            value: shown.every((item) => item.values[index] === null)
              ? null
              : shown.reduce((sum, item) => sum + (item.values[index] ?? 0), 0),
            segments: shown
              .map((item) => ({
                key: item.label,
                color: item.color,
                weight: item.values[index] ?? 0,
              }))
              .filter((segment) => segment.weight > 0),
          },
        ]
      : shown.map((item) => ({
          key: item.label,
          value: item.values[index],
          segments: [{ key: item.label, color: categoryColors?.[index] ?? item.color, weight: 1 }],
        })),
  );
  const wholeNumbers = series.every((item) =>
    item.values.every((value) => value === null || Number.isInteger(value)),
  );
  const tallest = Math.max(...bars.flat().map((bar) => bar.value ?? min));
  // Rounded from min, so an axis starting at 1 never ends at 1 too.
  const top = max ?? min + roundAxisMax(tallest - min, wholeNumbers);
  const heightOf = (value: number) => `${(Math.max(0, value - min) / (top - min)) * 100}%`;
  const ticks = [top, (top + min) / 2, min];
  const tickFormat = tickFormatFor(ticks);
  const tickY = (tick: number) => ((top - tick) / (top - min)) * PLOT_HEIGHT;
  // Only counts get their value on a bar: how many decimals a score shows is its page's
  // call. And only while the category labels fit side by side, so values can't overlap.
  const showValues = wholeNumbers && labelStep === 1 && bars.flat().length <= MAX_VALUE_LABELS;

  const describe = (index: number) =>
    `${categories[index]}: ${shown
      .map((item) => {
        const amount = item.values[index];
        const value = amount === null ? "no value" : formatCount(amount);
        return series.length > 1 ? `${item.label} ${value}` : value;
      })
      .join(", ")}`;

  const toggleSeries = (seriesLabel: string, isShown: boolean) =>
    setHidden((current) => {
      const next = new Set(current);
      if (isShown) next.delete(seriesLabel);
      else next.add(seriesLabel);
      return next;
    });

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      {series.length > 1 && (
        <ChartLegend
          series={series.map((item) => ({ label: item.label, color: item.color }))}
          toggle={{ hidden, onChange: toggleSeries }}
        />
      )}
      {/* The top padding holds the value on a bar as tall as the axis. */}
      <Box sx={{ display: "flex", gap: tokens.space.sm, pt: tokens.space.lg }}>
        <Box
          aria-hidden
          sx={{ position: "relative", flex: "none", width: AXIS_WIDTH, height: PLOT_HEIGHT }}
        >
          {ticks.map((tick) => (
            <Typography
              key={tick}
              variant="small"
              // Centred on its line, so the top tick lines up with a bar that reaches it.
              sx={{
                position: "absolute",
                right: 0,
                top: tickY(tick),
                transform: "translateY(-50%)",
                color: "text.secondary",
              }}
            >
              {tickFormat.format(tick)}
            </Typography>
          ))}
        </Box>
        <Box sx={{ position: "relative", flex: 1, minWidth: 0 }}>
          {/* Faint lines at the ticks, and one axis line under every column. */}
          {ticks.map((tick) => (
            <Box
              key={tick}
              aria-hidden
              sx={{
                position: "absolute",
                left: 0,
                right: 0,
                top: tickY(tick),
                borderTop: 1,
                borderColor: tick === min ? tokens.color.surfaceSecondary : tokens.color.chartGrid,
              }}
            />
          ))}
          <Box
            ref={listRef}
            role="list"
            aria-label={label}
            sx={{ position: "relative", display: "flex", gap: BAR_GAP }}
          >
            {categories.map((category, index) => (
              <Tooltip key={category} title={describe(index)}>
                <Box
                  role="listitem"
                  aria-label={describe(index)}
                  sx={{
                    flex: 1,
                    minWidth: 0,
                    display: "flex",
                    flexDirection: "column",
                    gap: 0.75,
                  }}
                >
                  <Box
                    sx={{
                      height: PLOT_HEIGHT,
                      display: "flex",
                      justifyContent: "center",
                      alignItems: "flex-end",
                      gap: BAR_GAP,
                    }}
                  >
                    {bars[index].map((bar) => (
                      <Box
                        key={bar.key}
                        sx={{
                          position: "relative",
                          flex: `0 1 ${MAX_BAR_WIDTH}px`,
                          height: heightOf(bar.value ?? min),
                          display: "flex",
                          // The first series sits on the axis.
                          flexDirection: "column-reverse",
                          gap: BAR_GAP,
                          "& > :last-child": { borderRadius: "2px 2px 0 0" },
                        }}
                      >
                        {showValues && bar.value !== null && (
                          <Typography
                            aria-hidden
                            variant="small"
                            sx={{
                              position: "absolute",
                              bottom: "100%",
                              left: "50%",
                              transform: "translateX(-50%)",
                              mb: tokens.space.xs,
                              whiteSpace: "nowrap",
                            }}
                          >
                            {formatCount(bar.value)}
                          </Typography>
                        )}
                        {bar.segments.map((segment) => (
                          <Box
                            key={segment.key}
                            sx={{ flex: `${segment.weight} 1 0`, bgcolor: segment.color }}
                          />
                        ))}
                      </Box>
                    ))}
                  </Box>
                  {/* A flex row centres a label wider than its column over its hidden
                      neighbours, instead of cutting it off. */}
                  <Box aria-hidden sx={{ display: "flex", justifyContent: "center" }}>
                    <Typography
                      data-axis-label
                      variant="small"
                      sx={{
                        color: "text.secondary",
                        whiteSpace: "nowrap",
                        // Hidden, not left out: every column keeps its height, every label its width.
                        visibility: index % labelStep === 0 ? "visible" : "hidden",
                      }}
                    >
                      {category}
                    </Typography>
                  </Box>
                </Box>
              </Tooltip>
            ))}
          </Box>
        </Box>
      </Box>
    </Box>
  );
}
