import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { ChartLegend } from "../../../design-system";
import { tokens } from "../../../design-system/theme";

// Sizes from the Figma chart.
const LABEL_WIDTH = 100;
const BAR_HEIGHT = 8;

const POPULATION_COLORS = [tokens.color.accent, tokens.color.heading];

type EmotionsByPopulationChartProps = {
  populations: string[];
  /** Each emotion with each population's average share of it, in percent. */
  emotions: { emotion: string; shares: number[] }[];
};

/** Horizontal bars, one per population, for each emotion. */
export function EmotionsByPopulationChart({
  populations,
  emotions,
}: EmotionsByPopulationChartProps) {
  const top = Math.max(...emotions.flatMap((emotion) => emotion.shares));

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <ChartLegend
        series={populations.map((label, index) => ({ label, color: POPULATION_COLORS[index] }))}
      />
      <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none" }}>
        {emotions.map((emotion) => (
          <Box
            component="li"
            key={emotion.emotion}
            aria-label={`${emotion.emotion}: ${emotion.shares
              .map((share, index) => `${populations[index]} ${share.toFixed(1)}%`)
              .join(", ")}`}
            sx={{ display: "flex", alignItems: "center", gap: tokens.space.md, py: 0.75 }}
          >
            <Typography variant="body" sx={{ width: LABEL_WIDTH, flexShrink: 0 }}>
              {emotion.emotion}
            </Typography>
            <Box
              aria-hidden
              sx={{ flex: 1, display: "flex", flexDirection: "column", gap: tokens.space.xs }}
            >
              {emotion.shares.map((share, index) => (
                <Box
                  key={populations[index]}
                  sx={{ display: "flex", alignItems: "center", gap: 0.75 }}
                >
                  <Box
                    sx={{
                      // The longest bar leaves room for its label.
                      width: `calc(${(share / top) * 100}% - ${tokens.space["2xl"]})`,
                      height: BAR_HEIGHT,
                      borderRadius: 0.25,
                      bgcolor: POPULATION_COLORS[index],
                    }}
                  />
                  <Typography variant="small" sx={{ color: "text.secondary" }}>
                    {share.toFixed(1)}%
                  </Typography>
                </Box>
              ))}
            </Box>
          </Box>
        ))}
      </Box>
    </Box>
  );
}
