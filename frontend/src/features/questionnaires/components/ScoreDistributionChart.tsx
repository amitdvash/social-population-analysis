import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { ChartLegend } from "../../../design-system";
import { tokens } from "../../../design-system/theme";

// Sizes from the Figma chart: plot height, bar width and the gap between a band's bars.
const PLOT_HEIGHT = 180;
const BAR_WIDTH = 40;
const AXIS_WIDTH = 44;

const POPULATION_COLORS = [tokens.color.accent, tokens.color.heading];

type ScoreDistributionChartProps = {
  populations: string[];
  /** Per band, each population's share of authors, in percent. */
  bands: { band: string; shares: number[] }[];
};

/** Grouped columns: for each severity band, the share of each population's authors in it. */
export function ScoreDistributionChart({ populations, bands }: ScoreDistributionChartProps) {
  const top = Math.max(20, Math.ceil(Math.max(...bands.flatMap((band) => band.shares)) / 20) * 20);
  const ticks = [top, top / 2, 0];

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <ChartLegend
        series={populations.map((label, index) => ({ label, color: POPULATION_COLORS[index] }))}
      />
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
              {tick === 0 ? "0" : `${tick}%`}
            </Typography>
          ))}
        </Box>
        <Box
          role="list"
          aria-label="Share of authors per band"
          sx={{
            flex: 1,
            minWidth: 0,
            display: "flex",
            justifyContent: "space-around",
            gap: { xs: tokens.space.sm, md: 0 },
          }}
        >
          {bands.map((band) => (
            <Box
              key={band.band}
              role="listitem"
              aria-label={`${band.band}: ${band.shares
                .map((share, index) => `${populations[index]} ${share}%`)
                .join(", ")}`}
              // On a phone the bands share the width and the bars shrink, so the chart fits.
              sx={{
                flex: { xs: 1, md: "none" },
                minWidth: 0,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: 0.75,
              }}
            >
              <Box
                sx={{
                  height: PLOT_HEIGHT,
                  alignSelf: { xs: "stretch", md: "auto" },
                  display: "flex",
                  alignItems: "flex-end",
                  gap: tokens.space.xs,
                  borderBottom: 1,
                  borderColor: tokens.color.surfaceSecondary,
                }}
              >
                {band.shares.map((share, index) => (
                  <Box
                    key={populations[index]}
                    sx={{
                      width: { md: BAR_WIDTH },
                      flex: { xs: 1, md: "none" },
                      height: `${(share / top) * 100}%`,
                      bgcolor: POPULATION_COLORS[index],
                      borderRadius: "2px 2px 0 0",
                    }}
                  />
                ))}
              </Box>
              <Typography variant="small" sx={{ color: "text.secondary", textAlign: "center" }}>
                {band.band}
              </Typography>
            </Box>
          ))}
        </Box>
      </Box>
    </Box>
  );
}
