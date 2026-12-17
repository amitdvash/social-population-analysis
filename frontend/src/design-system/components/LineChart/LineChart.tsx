import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState } from "react";

import { tokens } from "../../theme";

const PLOT_HEIGHT = 180;
const AXIS_WIDTH = 44;
// Room at each end of the plot, so the first and last points aren't cut in half.
const PLOT_INSET = 6;
const LINE_WIDTH = 2;
const POINT_RADIUS = 3;
const ACTIVE_POINT_RADIUS = 5;
const SWATCH_SIZE = 10;
// The least space between two labels under the axis.
const LABEL_GAP = 8;

const valueFormat = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export type LineSeries = {
  label: string;
  color: string;
  /** One value per category, in the order of `categories`; null leaves a gap in the line. */
  values: (number | null)[];
  /**
   * One per category, said after the value in the tooltip, e.g. "412 authors"; where the
   * value is null, said instead of it, e.g. "no posts".
   */
  notes?: string[];
};

export type LineChartProps = {
  /** What the chart shows, e.g. "Fear"; screen readers hear it with the series and the range. */
  label: string;
  /** The labels under the axis, one per point, e.g. "9 Dec". */
  categories: string[];
  /** The tooltip's title for each point, e.g. "9 Dec 2026"; the axis label by default. */
  categoryTitles?: string[];
  series: LineSeries[];
  /** Lowest value on the axis. */
  min?: number;
  /** Highest value on the axis; by default the highest value. Pass one to share an axis. */
  max?: number;
};

/** The SVG path of a line through `values`, broken wherever a value is null. */
function linePath(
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
const lonePoints = (values: (number | null)[]) =>
  values.flatMap((value, index) =>
    value !== null && (values[index - 1] ?? null) === null && (values[index + 1] ?? null) === null
      ? [index]
      : [],
  );

function pointText(item: LineSeries, index: number): string {
  const value = item.values[index];
  const note = item.notes?.[index];
  if (value === null) return note ?? "no value";
  return note ? `${valueFormat.format(value)} · ${note}` : valueFormat.format(value);
}

/**
 * Lines over a run of categories, e.g. one per population over the months, from `min` (0 by
 * default). A null value is a gap, never a 0. Hover or the arrow keys show each point's values.
 */
export function LineChart({
  label,
  categories,
  categoryTitles = categories,
  series,
  min = 0,
  max,
}: LineChartProps) {
  const plotRef = useRef<HTMLDivElement>(null);
  const probeRef = useRef<HTMLSpanElement>(null);
  const [width, setWidth] = useState(0);
  const [labelWidth, setLabelWidth] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  // Only a point reached with the keys is read out, so moving a mouse across hundreds of
  // days doesn't queue hundreds of announcements.
  const [byKeyboard, setByKeyboard] = useState(false);

  useEffect(() => {
    const plot = plotRef.current;
    const probe = probeRef.current;
    if (!plot || !probe) return;
    const observer = new ResizeObserver(() => {
      setWidth(plot.getBoundingClientRect().width);
      setLabelWidth(probe.getBoundingClientRect().width);
    });
    // The probe too, since it widens when the web font arrives or the labels change.
    observer.observe(plot);
    observer.observe(probe);
    return () => observer.disconnect();
  }, []);

  const count = categories.length;
  const active = hovered !== null && hovered < count ? hovered : null;
  const pitch = count > 1 ? Math.max(0, width - 2 * PLOT_INSET) / (count - 1) : width;
  const xOf = (index: number) => (count > 1 ? PLOT_INSET + index * pitch : width / 2);
  const nearestIndex = (x: number) =>
    count > 1 ? Math.min(count - 1, Math.max(0, Math.round((x - PLOT_INSET) / pitch))) : 0;

  // A loop, not Math.max(...values): years of days can hold more values than a call takes.
  const highest = series.reduce(
    (most, item) =>
      item.values.reduce<number>(
        (seriesMost, value) => Math.max(seriesMost, value ?? -Infinity),
        most,
      ),
    -Infinity,
  );
  const top = max ?? (highest > min ? highest : min + 1);
  const range = top - min || 1;
  const yOf = (value: number) =>
    PLOT_HEIGHT - ((Math.min(Math.max(value, min), top) - min) / range) * PLOT_HEIGHT;
  const ticks = [top, (top + min) / 2, min];

  // Kept inside the plot, the first label sits up to this far right of its point, and the
  // last one this far left, towards their neighbours.
  const edgeShift = Math.max(0, labelWidth / 2 - PLOT_INSET);
  // A label goes under every labelStep-th point, as often as labels fit side by side with
  // room for an edge label's shift, so they stay evenly spaced. Before the chart is measured
  // only the first shows, so thousands of days don't all render once.
  const labelStep =
    pitch > 0 ? Math.max(1, Math.ceil((labelWidth + LABEL_GAP + edgeShift) / pitch)) : count;
  const longestLabel = categories.reduce(
    (longest, category) => (category.length > longest.length ? category : longest),
    "",
  );
  // Kept inside the plot, so the first and last labels don't stick out of the card.
  const labelLeft = (index: number) =>
    Math.min(
      Math.max(xOf(index), labelWidth / 2),
      Math.max(labelWidth / 2, width - labelWidth / 2),
    );
  // The step leaves room for one edge's shift, not both: when only two labels fit and both
  // are moved in, the second is left out rather than drawn over the first.
  const labelIndexes: number[] = [];
  let lastLabelEnd = -Infinity;
  for (let index = 0; index < count; index += labelStep) {
    const start = labelLeft(index) - labelWidth / 2;
    if (start >= lastLabelEnd + LABEL_GAP) {
      labelIndexes.push(index);
      lastLabelEnd = start + labelWidth;
    }
  }

  const categoryRange =
    count === 0
      ? ""
      : count === 1
        ? categoryTitles[0]
        : `${categoryTitles[0]} to ${categoryTitles[count - 1]}`;
  const summary = `${label}: ${series.map((item) => item.label).join(", ")}, ${categoryRange}`;
  const announcement =
    active === null || !byKeyboard
      ? ""
      : `${categoryTitles[active]}. ${series.map((item) => `${item.label}: ${pointText(item, active)}`).join(". ")}`;

  function showNearest(event: React.PointerEvent<HTMLElement>) {
    const plot = event.currentTarget.getBoundingClientRect();
    setHovered(nearestIndex(event.clientX - plot.left));
    setByKeyboard(false);
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const moves: Record<string, number> = {
      ArrowLeft: active === null ? count - 1 : Math.max(0, active - 1),
      ArrowRight: active === null ? 0 : Math.min(count - 1, active + 1),
      Home: 0,
      End: count - 1,
    };
    if (event.key in moves && count > 0) {
      event.preventDefault();
      setHovered(moves[event.key]);
      setByKeyboard(true);
    } else if (event.key === "Escape") {
      setHovered(null);
    }
  }

  return (
    <Box sx={{ display: "flex", gap: tokens.space.sm }}>
      <Box aria-hidden sx={{ position: "relative", width: AXIS_WIDTH, height: PLOT_HEIGHT }}>
        {ticks.map((tick, index) => (
          <Typography
            key={index}
            variant="small"
            sx={{
              position: "absolute",
              right: 0,
              top: yOf(tick),
              transform: "translateY(-50%)",
              color: "text.secondary",
            }}
          >
            {valueFormat.format(tick)}
          </Typography>
        ))}
      </Box>
      <Box sx={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 0.75 }}>
        <Box
          ref={plotRef}
          role="img"
          aria-label={summary}
          tabIndex={0}
          onKeyDown={onKeyDown}
          onBlur={() => setHovered(null)}
          onPointerMove={showNearest}
          // A tap on a touch screen moves no pointer, so it shows the nearest period too.
          onPointerDown={showNearest}
          // A finger leaves as it lifts, so a tap keeps its tooltip; blur hides it.
          onPointerLeave={(event) => event.pointerType === "mouse" && setHovered(null)}
          sx={{
            position: "relative",
            height: PLOT_HEIGHT,
            borderRadius: tokens.radius.sm,
            "&:focus-visible": { outline: `2px solid ${tokens.color.accent}`, outlineOffset: 2 },
          }}
        >
          <svg
            width={width}
            height={PLOT_HEIGHT}
            aria-hidden
            style={{ display: "block", overflow: "visible" }}
          >
            {/* Grid and guide colours that no population has, so no line can hide in them. */}
            {ticks.map((tick, index) => (
              <line
                key={index}
                x1={0}
                x2={width}
                y1={yOf(tick)}
                y2={yOf(tick)}
                stroke={tokens.color.tableHeader}
              />
            ))}
            {active !== null && (
              <line
                data-guide
                x1={xOf(active)}
                x2={xOf(active)}
                y1={0}
                y2={PLOT_HEIGHT}
                stroke={tokens.color.text}
                strokeDasharray="4 4"
              />
            )}
            {series.map((item) => (
              <g key={item.label} data-series={item.label}>
                <path
                  d={linePath(item.values, xOf, yOf)}
                  fill="none"
                  stroke={item.color}
                  strokeWidth={LINE_WIDTH}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
                {lonePoints(item.values).map((index) => (
                  <circle
                    key={index}
                    data-lone-point
                    cx={xOf(index)}
                    cy={yOf(item.values[index] ?? min)}
                    r={POINT_RADIUS}
                    fill={item.color}
                  />
                ))}
              </g>
            ))}
            {active !== null &&
              series.map((item) => {
                const value = item.values[active];
                return (
                  value !== null && (
                    <circle
                      key={item.label}
                      data-active-point
                      cx={xOf(active)}
                      cy={yOf(value)}
                      r={ACTIVE_POINT_RADIUS}
                      fill={item.color}
                      stroke={tokens.color.surface}
                      strokeWidth={2}
                    />
                  )
                );
              })}
          </svg>
          <Tooltip
            open={active !== null}
            placement="top"
            disableHoverListener
            disableFocusListener
            disableTouchListener
            describeChild
            title={
              active === null ? (
                ""
              ) : (
                <Box component="span" sx={{ display: "flex", flexDirection: "column", gap: 0.5 }}>
                  <Box component="span" sx={{ fontWeight: "fontWeightBold" }}>
                    {categoryTitles[active]}
                  </Box>
                  {series.map((item) => (
                    <Box
                      component="span"
                      key={item.label}
                      sx={{ display: "flex", alignItems: "center", gap: 0.75 }}
                    >
                      <Box
                        component="span"
                        aria-hidden
                        sx={{
                          flex: "none",
                          width: SWATCH_SIZE,
                          height: SWATCH_SIZE,
                          borderRadius: 0.25,
                          bgcolor: item.color,
                        }}
                      />
                      {item.label}: {pointText(item, active)}
                    </Box>
                  ))}
                </Box>
              )
            }
          >
            {/* Remounted at each point, so the tooltip moves to it. */}
            <Box
              key={active ?? -1}
              aria-hidden
              sx={{
                position: "absolute",
                top: 0,
                left: xOf(active ?? 0),
                width: 0,
                height: 0,
                pointerEvents: "none",
              }}
            />
          </Tooltip>
        </Box>
        <Box aria-hidden sx={{ position: "relative" }}>
          {/* Measures the longest label, to know how many fit; never seen. */}
          <Typography
            ref={probeRef}
            data-axis-probe
            variant="small"
            sx={{ display: "inline-block", visibility: "hidden", whiteSpace: "nowrap" }}
          >
            {longestLabel}
          </Typography>
          {labelIndexes.map((index) => (
            <Typography
              key={index}
              data-axis-label
              variant="small"
              sx={{
                position: "absolute",
                top: 0,
                left: labelLeft(index),
                transform: "translateX(-50%)",
                color: "text.secondary",
                whiteSpace: "nowrap",
              }}
            >
              {categories[index]}
            </Typography>
          ))}
        </Box>
      </Box>
      <Box
        aria-live="polite"
        sx={{
          position: "absolute",
          width: "1px",
          height: "1px",
          overflow: "hidden",
          clipPath: "inset(50%)",
          whiteSpace: "nowrap",
        }}
      >
        {announcement}
      </Box>
    </Box>
  );
}
