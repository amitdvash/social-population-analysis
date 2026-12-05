import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { ChartLegend } from "../../../design-system";
import { tokens } from "../../../design-system/theme";

// Sizes from the Figma chart.
const POPULATION_LABEL_WIDTH = 70;
const BAR_HEIGHT = 22;
const BAR_MAX_WIDTH = 760;
// A segment narrower than this has no room for its percent.
const MIN_LABELLED_SHARE = 6;

// From "Not at all" (lightest) to the most frequent answer (darkest); orange marks the
// answer that starts to count as a symptom.
const ANSWER_COLORS = [
  tokens.color.surfaceSecondary,
  tokens.color.border,
  tokens.color.accent,
  tokens.color.heading,
];

type AnswersPerItemChartProps = {
  populations: string[];
  answerLabels: string[];
  /** Per item, per population: the share of each answer, in percent. */
  items: { text: string; shares: number[][] }[];
};

/** For each item, one stacked bar per population: how the LLM answered it for those authors. */
export function AnswersPerItemChart({
  populations,
  answerLabels,
  items,
}: AnswersPerItemChartProps) {
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <ChartLegend
        series={answerLabels.map((label, index) => ({ label, color: ANSWER_COLORS[index] }))}
      />
      {items.map((item, itemIndex) => (
        <Box
          key={item.text}
          sx={{ display: "flex", flexDirection: "column", gap: tokens.space.xs }}
        >
          <Typography variant="bodyStrong" component="h3">
            {itemIndex + 1}. {item.text}
          </Typography>
          {item.shares.map((shares, populationIndex) => (
            <Box
              key={populations[populationIndex]}
              sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}
            >
              <Typography
                variant="small"
                sx={{ width: POPULATION_LABEL_WIDTH, color: "text.secondary" }}
              >
                {populations[populationIndex]}
              </Typography>
              <Box
                role="img"
                aria-label={`${populations[populationIndex]}: ${shares
                  .map((share, index) => `${answerLabels[index]} ${share}%`)
                  .join(", ")}`}
                sx={{
                  flex: 1,
                  maxWidth: BAR_MAX_WIDTH,
                  height: BAR_HEIGHT,
                  display: "flex",
                  borderRadius: tokens.radius.sm,
                  overflow: "hidden",
                }}
              >
                {shares.map((share, index) => (
                  <Box
                    key={answerLabels[index]}
                    aria-hidden
                    sx={{
                      width: `${share}%`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      bgcolor: ANSWER_COLORS[index],
                      color: index === ANSWER_COLORS.length - 1 ? "common.white" : "text.primary",
                      typography: "small",
                    }}
                  >
                    {share >= MIN_LABELLED_SHARE && `${share}%`}
                  </Box>
                ))}
              </Box>
            </Box>
          ))}
        </Box>
      ))}
    </Box>
  );
}
