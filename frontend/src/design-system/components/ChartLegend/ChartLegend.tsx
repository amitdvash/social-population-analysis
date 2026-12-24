import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";
import { CheckboxField } from "../CheckboxField/CheckboxField";

const SWATCH_SIZE = 12;

export type ChartSeries = { label: string; color: string };

export type ChartLegendProps = {
  series: ChartSeries[];
  /** Makes each item a checkbox that shows or hides its series; `hidden` holds the unticked ones. */
  toggle?: { hidden: ReadonlySet<string>; onChange: (label: string, shown: boolean) => void };
};

function Swatch({ color }: { color: string }) {
  return (
    <Box
      component="span"
      aria-hidden
      sx={{
        flex: "none",
        width: SWATCH_SIZE,
        height: SWATCH_SIZE,
        borderRadius: 0.25,
        bgcolor: color,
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
                  <Swatch color={item.color} />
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
              <Swatch color={item.color} />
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
