import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState } from "react";

import { formatCount } from "../../../shared/format";
import { barAxisTop, shownSeries, tickFormatFor } from "../../chartScale";
import { barPatternStyle, type BarPattern } from "../../chartStyles";
import { theme, tokens } from "../../theme";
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
// The line height of the labels' text style, `small`: how far apart turned labels must be.
const LABEL_LINE_HEIGHT = parseFloat(String(theme.typography.small.lineHeight));
// Upright labels need columns at least a line and a gap apart; narrower ones scroll.
const MIN_UPRIGHT_PITCH = LABEL_LINE_HEIGHT + LABEL_GAP;

export type BarSeries = {
  label: string;
  color: string;
  /** One value per category, in the order of `categories`; null is no value, and no bar. */
  values: (number | null)[];
  /** A pattern over the colour, so the series stays apart without colour; solid by default. */
  pattern?: BarPattern;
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
  /** Writes a value in the tooltip, e.g. a score with two decimals; counts by default. */
  valueFormat?: (value: number) => string;
  /**
   * Shows every label, e.g. when each names a different score: when they don't fit side by
   * side they turn 45°, or upright when 45° is still too tight, and columns too narrow even
   * for upright labels scroll sideways.
   */
  rotateLabels?: boolean;
  /**
   * The series unticked in the legend, for a page that needs them, e.g. to draw a figure of
   * what is on screen. Without it the chart keeps them itself.
   */
  hidden?: ReadonlySet<string>;
  /** Called with the new set when the legend ticks or unticks a series. */
  onHiddenChange?: (hidden: ReadonlySet<string>) => void;
};

type Bar = {
  key: string;
  value: number | null;
  segments: { key: string; color: string; pattern?: BarPattern; weight: number }[];
};

/** Bars on one axis that starts at `min` (0 by default), for one or more series. */
export function BarChart({
  label,
  categories,
  series,
  layout = "grouped",
  min = 0,
  max,
  categoryColors,
  valueFormat = formatCount,
  rotateLabels = false,
  hidden: controlledHidden,
  onHiddenChange,
}: BarChartProps) {
  const plotRef = useRef<HTMLDivElement>(null);
  // A label goes under every labelStep-th column: as often as labels fit side by side.
  const [labelStep, setLabelStep] = useState(1);
  const [widestLabel, setWidestLabel] = useState(0);
  // Whether labels turned 45° sit far enough apart across their slant, pitch × √½.
  const [fitsAt45, setFitsAt45] = useState(true);
  // Whether the columns are too narrow even for upright labels, so the plot scrolls sideways.
  const [scrolls, setScrolls] = useState(false);
  const [ownHidden, setOwnHidden] = useState<ReadonlySet<string>>(new Set());
  const hidden = controlledHidden ?? ownHidden;
  useEffect(() => {
    const plot = plotRef.current;
    if (!plot) return;
    // A rotated label's box is its rotated outline, so rotating labels are measured by an
    // unrotated copy of each.
    const labels = Array.from(
      plot.querySelectorAll(rotateLabels ? "[data-axis-probe]" : "[data-axis-label]"),
    );
    const observer = new ResizeObserver(() => {
      // The plot's own width, which a scrolling list's columns don't widen.
      const pitch = plot.getBoundingClientRect().width / labels.length;
      const widest = Math.max(
        ...labels.map((axisLabel) => axisLabel.getBoundingClientRect().width),
      );
      // A chart that isn't laid out (display: none) is 0 px wide; it measures again when shown.
      if (pitch > 0) {
        setLabelStep(Math.max(1, Math.ceil((widest + LABEL_GAP) / pitch)));
        setWidestLabel(widest);
        setFitsAt45(pitch * Math.SQRT1_2 >= MIN_UPRIGHT_PITCH);
        setScrolls(pitch < MIN_UPRIGHT_PITCH);
      }
    });
    // The labels too, since they widen when the web font arrives.
    for (const element of [plot, ...labels]) observer.observe(element);
    return () => observer.disconnect();
  }, [categories, rotateLabels]);
  const angle = !rotateLabels || labelStep === 1 ? 0 : fitsAt45 ? 45 : 90;
  const scrolling = rotateLabels && scrolls;

  const shown = shownSeries(series, hidden);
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
                pattern: item.pattern,
                weight: item.values[index] ?? 0,
              }))
              .filter((segment) => segment.weight > 0),
          },
        ]
      : shown.map((item) => ({
          key: item.label,
          value: item.values[index],
          segments: [
            {
              key: item.label,
              color: categoryColors?.[index] ?? item.color,
              pattern: item.pattern,
              weight: 1,
            },
          ],
        })),
  );
  const wholeNumbers = series.every((item) =>
    item.values.every((value) => value === null || Number.isInteger(value)),
  );
  const tallest = Math.max(...bars.flat().map((bar) => bar.value ?? min));
  const top = max ?? barAxisTop(tallest, min, wholeNumbers);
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
        const value = amount === null ? "no value" : valueFormat(amount);
        return series.length > 1 ? `${item.label} ${value}` : value;
      })
      .join(", ")}`;

  const toggleSeries = (seriesLabel: string, isShown: boolean) => {
    const next = new Set(hidden);
    if (isShown) next.delete(seriesLabel);
    else next.add(seriesLabel);
    if (controlledHidden === undefined) setOwnHidden(next);
    onHiddenChange?.(next);
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      {series.length > 1 && (
        <ChartLegend
          series={series.map((item) => ({
            label: item.label,
            color: item.color,
            pattern: item.pattern,
          }))}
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
        <Box
          ref={plotRef}
          sx={{
            flex: 1,
            minWidth: 0,
            // Only when it scrolls: a clipping box would cut off a 45° label running past the
            // first column, and upright labels stay over their own columns.
            ...(scrolling && {
              // It takes in the room above the bars, so their values aren't clipped.
              overflowX: "auto",
              overflowY: "hidden",
              pt: tokens.space.lg,
              mt: `-${tokens.space.lg}`,
            }),
          }}
        >
          {/* The grid lines and the columns share one width, so a scrolled plot keeps its lines. */}
          <Box
            data-plot-area
            sx={{
              position: "relative",
              minWidth: scrolling ? categories.length * MIN_UPRIGHT_PITCH : undefined,
            }}
          >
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
                  borderColor:
                    tick === min ? tokens.color.surfaceSecondary : tokens.color.chartGrid,
                }}
              />
            ))}
            <Box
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
                              data-pattern={segment.pattern}
                              sx={{
                                flex: `${segment.weight} 1 0`,
                                ...(segment.pattern
                                  ? barPatternStyle(segment.pattern, segment.color)
                                  : { bgcolor: segment.color }),
                              }}
                            />
                          ))}
                        </Box>
                      ))}
                    </Box>
                    {angle > 0 ? (
                      // The label ends under its column's middle and runs down to the left.
                      <Box
                        aria-hidden
                        sx={{
                          position: "relative",
                          // The slant's height, and a line for the text's own height across it.
                          height:
                            widestLabel * Math.sin((angle * Math.PI) / 180) + LABEL_LINE_HEIGHT,
                        }}
                      >
                        <Typography
                          data-axis-label
                          data-rotated={angle}
                          variant="small"
                          sx={{
                            position: "absolute",
                            right: "50%",
                            top: 0,
                            color: "text.secondary",
                            whiteSpace: "nowrap",
                            transform: `rotate(-${angle}deg)`,
                            transformOrigin: "100% 50%",
                          }}
                        >
                          {category}
                        </Typography>
                      </Box>
                    ) : (
                      // A flex row centres a label wider than its column over its hidden
                      // neighbours, instead of cutting it off.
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
                    )}
                    {rotateLabels && (
                      // In a box of no size, so it takes no room and adds no scrolling.
                      <Box
                        aria-hidden
                        sx={{ position: "absolute", width: 0, height: 0, overflow: "hidden" }}
                      >
                        <Typography
                          data-axis-probe
                          variant="small"
                          sx={{
                            display: "inline-block",
                            whiteSpace: "nowrap",
                            visibility: "hidden",
                          }}
                        >
                          {category}
                        </Typography>
                      </Box>
                    )}
                  </Box>
                </Tooltip>
              ))}
            </Box>
          </Box>
        </Box>
      </Box>
    </Box>
  );
}
