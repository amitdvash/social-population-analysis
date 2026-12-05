import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

const SWATCH_SIZE = 12;

export type ChartSeries = { label: string; color: string };

export type ChartLegendProps = { series: ChartSeries[] };

/** The swatches above a chart that name each colour, e.g. Doctors and Nurses. */
export function ChartLegend({ series }: ChartLegendProps) {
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
          <Box
            aria-hidden
            sx={{
              width: SWATCH_SIZE,
              height: SWATCH_SIZE,
              borderRadius: 0.25,
              bgcolor: item.color,
            }}
          />
          <Typography variant="small" component="span">
            {item.label}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
