import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { barPatternStyle, DASH_ARRAYS, type BarPattern, type LineDash } from "../../chartStyles";
import { tokens } from "../../theme";
import { CheckboxField } from "../CheckboxField/CheckboxField";

const SWATCH_SIZE = 12;
// Long enough to show a whole long dash and its gap.
const LINE_SWATCH_WIDTH = 28;

export type ChartSeries = {
  label: string;
  color: string;
  /** Draws the swatch as a line with this dash, as LineChart draws the series. */
  dash?: LineDash;
  /** Fills the swatch with this pattern, as BarChart draws the series. */
  pattern?: BarPattern;
};

export type ChartLegendProps = {
  series: ChartSeries[];
  /** Makes each item a checkbox that shows or hides its series; `hidden` holds the unticked ones. */
  toggle?: { hidden: ReadonlySet<string>; onChange: (label: string, shown: boolean) => void };
};

function Swatch({ color, dash, pattern }: Omit<ChartSeries, "label">) {
  if (dash) {
    return (
      <Box
        component="svg"
        aria-hidden
        data-swatch-dash={dash}
        width={LINE_SWATCH_WIDTH}
        height={SWATCH_SIZE}
        sx={{ flex: "none", display: "block" }}
      >
        <line
          x1={2}
          x2={LINE_SWATCH_WIDTH - 2}
          y1={SWATCH_SIZE / 2}
          y2={SWATCH_SIZE / 2}
          stroke={color}
          strokeWidth={2}
          strokeLinecap="round"
          strokeDasharray={DASH_ARRAYS[dash]}
        />
      </Box>
    );
  }
  return (
    <Box
      component="span"
      aria-hidden
      data-swatch-pattern={pattern}
      sx={{
        flex: "none",
        width: SWATCH_SIZE,
        height: SWATCH_SIZE,
        borderRadius: 0.25,
        ...(pattern ? barPatternStyle(pattern, color) : { bgcolor: color }),
      }}
    />
  );
}

/** The swatches above a chart that name each colour, e.g. Doctors and Nurses. */
export function ChartLegend({ series, toggle }: ChartLegendProps) {
  const shownCount = series.filter((item) => !toggle?.hidden.has(item.label)).length;

  return (
    <Box
      component="ul"
      sx={{
        m: 0,
        p: 0,
        listStyle: "none",
        display: "flex",
        flexWrap: "wrap",
        gap: tokens.space.md,
      }}
    >
      {series.map((item) => (
        <Box
          component="li"
          key={item.label}
          sx={{ display: "flex", alignItems: "center", gap: 0.75 }}
        >
          {toggle ? (
            <CheckboxField
              label={
                <Box component="span" sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
                  <Swatch color={item.color} dash={item.dash} pattern={item.pattern} />
                  {item.label}
                </Box>
              }
              checked={!toggle.hidden.has(item.label)}
              // The last series shown can't be hidden, so the chart is never empty.
              disabled={shownCount === 1 && !toggle.hidden.has(item.label)}
              onChange={(checked) => toggle.onChange(item.label, checked)}
            />
          ) : (
            <>
              <Swatch color={item.color} dash={item.dash} pattern={item.pattern} />
              <Typography variant="small" component="span">
                {item.label}
              </Typography>
            </>
          )}
        </Box>
      ))}
    </Box>
  );
}
