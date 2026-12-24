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

const tickFormat = new Intl.NumberFormat("en-US", {
  notation: "compact",
  maximumFractionDigits: 1,
});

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

/** Rounds up so the middle tick is a round number too: 1,310 -> 1,400, 65,000 -> 66,000. */
function roundAxisMax(value: number): number {
  if (value <= 0) return 1;
  const unit = 10 ** Math.floor(Math.log10(value)) / 10;
  return Math.ceil(value / (2 * unit)) * 2 * unit;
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

  const stacked = layout === "stacked";
  const totals = categories.map((_, index) =>
    stacked
      ? series.reduce((sum, item) => sum + (item.values[index] ?? 0), 0)
      : Math.max(...series.map((item) => item.values[index] ?? min)),
  );
  // Rounded from min, so an axis starting at 1 never ends at 1 too.
  const top = max ?? min + roundAxisMax(Math.max(...totals) - min);
  const heightOf = (value: number) => `${(Math.max(0, value - min) / (top - min)) * 100}%`;
  const ticks = [top, (top + min) / 2, min];

  const describe = (index: number) =>
    `${categories[index]}: ${series
      .map((item) => {
        const amount = item.values[index];
        const value = amount === null ? "no value" : formatCount(amount);
        return series.length > 1 ? `${item.label} ${value}` : value;
      })
      .join(", ")}`;

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      {series.length > 1 && (
        <ChartLegend series={series.map((item) => ({ label: item.label, color: item.color }))} />
      )}
      <Box sx={{ display: "flex", gap: tokens.space.sm }}>
        <Box
          aria-hidden
          sx={{
            width: AXIS_WIDTH,
            height: PLOT_HEIGHT,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            alignItems: "flex-end",
          }}
        >
          {ticks.map((tick) => (
            <Typography key={tick} variant="small" sx={{ color: "text.secondary" }}>
              {tickFormat.format(tick)}
            </Typography>
          ))}
        </Box>
        <Box
          ref={listRef}
          role="list"
          aria-label={label}
          sx={{ flex: 1, minWidth: 0, display: "flex", gap: BAR_GAP }}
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
                    borderBottom: 1,
                    borderColor: tokens.color.surfaceSecondary,
                  }}
                >
                  {stacked ? (
                    <Box
                      sx={{
                        flex: `0 1 ${MAX_BAR_WIDTH}px`,
                        height: heightOf(totals[index]),
                        display: "flex",
                        // The first series sits on the axis.
                        flexDirection: "column-reverse",
                        gap: BAR_GAP,
                        borderRadius: "2px 2px 0 0",
                        overflow: "hidden",
                      }}
                    >
                      {series
                        .filter((item) => (item.values[index] ?? 0) > 0)
                        .map((item) => (
                          <Box
                            key={item.label}
                            sx={{ flex: `${item.values[index]} 1 0`, bgcolor: item.color }}
                          />
                        ))}
                    </Box>
                  ) : (
                    series.map((item) => (
                      <Box
                        key={item.label}
                        sx={{
                          flex: `0 1 ${MAX_BAR_WIDTH}px`,
                          height: heightOf(item.values[index] ?? min),
                          bgcolor: categoryColors?.[index] ?? item.color,
                          borderRadius: "2px 2px 0 0",
                        }}
                      />
                    ))
                  )}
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
  );
}
