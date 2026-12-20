import Box from "@mui/material/Box";
import { lighten, useTheme } from "@mui/material/styles";
import Typography from "@mui/material/Typography";

import { ChartLegend } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount } from "../../../shared/format";

// Sizes from the Figma chart.
const GROUP_LABEL_WIDTH = 110;
const BAR_HEIGHT = 22;
const BAR_MAX_WIDTH = 760;
// A segment narrower than this has no room for its percent.
const MIN_LABELLED_SHARE = 6;
// How much the lowest score's colour is lightened; the highest one is the full colour.
const LIGHTEST = 0.8;

type AnswersPerItemChartProps = {
  /** Each allowed score and its label. */
  scale: Record<string, string>;
  /** The populations to compare; each has the same items in the same order. */
  groups: {
    label: string;
    items: { item_id: string; text: string; counts: Record<string, number> }[];
  }[];
};

/**
 * For each item, one stacked bar per population: how the LLM answered it for the authors it
 * gave a valid reply. The scale runs from light to dark, however many answers it has.
 */
export function AnswersPerItemChart({ scale, groups }: AnswersPerItemChartProps) {
  const { palette } = useTheme();
  const scores = Object.keys(scale).sort((a, b) => Number(a) - Number(b));
  const answers = [
    ...scores.map((score, index) => ({
      key: score,
      label: scale[score],
      color: lighten(tokens.color.heading, LIGHTEST * (1 - index / (scores.length - 1))),
    })),
    { key: "insufficient_evidence", label: "Not enough evidence", color: tokens.color.accentTint },
  ];

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <ChartLegend series={answers} />
      {groups[0].items.map((item, itemIndex) => (
        <Box
          key={item.item_id}
          sx={{ display: "flex", flexDirection: "column", gap: tokens.space.xs }}
        >
          <Typography variant="bodyStrong" component="h3">
            {itemIndex + 1}. {item.text}
          </Typography>
          {groups.map(({ label: groupLabel, items }) => {
            const { counts } = items[itemIndex];
            const authors = answers.reduce((sum, { key }) => sum + counts[key], 0);
            const given = answers
              .filter(({ key }) => counts[key] > 0)
              .map((answer) => ({
                ...answer,
                share: Math.round((counts[answer.key] / authors) * 100),
              }));
            const description = given
              .map(({ key, label, share }) => `${label} ${share}% (${formatCount(counts[key])})`)
              .join(", ");
            return (
              <Box
                key={groupLabel}
                sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}
              >
                <Typography
                  variant="small"
                  noWrap
                  title={groupLabel}
                  sx={{ width: GROUP_LABEL_WIDTH, flexShrink: 0, color: "text.secondary" }}
                >
                  {groupLabel}
                </Typography>
                {authors === 0 ? (
                  <Typography variant="small" sx={{ color: "text.secondary" }}>
                    No valid replies
                  </Typography>
                ) : (
                  <Box
                    role="img"
                    aria-label={`${groupLabel}: ${description}`}
                    sx={{
                      flex: 1,
                      maxWidth: BAR_MAX_WIDTH,
                      height: BAR_HEIGHT,
                      display: "flex",
                      borderRadius: tokens.radius.sm,
                      overflow: "hidden",
                    }}
                  >
                    {given.map(({ key, color, share }) => (
                      <Box
                        key={key}
                        aria-hidden
                        sx={{
                          flex: `${counts[key]} 1 0`,
                          minWidth: 0,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          bgcolor: color,
                          color: palette.getContrastText(color),
                          typography: "small",
                        }}
                      >
                        {share >= MIN_LABELLED_SHARE && `${share}%`}
                      </Box>
                    ))}
                  </Box>
                )}
              </Box>
            );
          })}
        </Box>
      ))}
    </Box>
  );
}
