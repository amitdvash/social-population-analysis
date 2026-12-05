import { alpha } from "@mui/material/styles";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { formatCount } from "../../../shared/format";
import { tokens } from "../../../design-system/theme";
import type { Topic } from "../api";

// Sizes from the Figma map: its height and the largest and smallest circle.
const MAP_HEIGHT = 360;
const MAX_DIAMETER = 92;
const MIN_DIAMETER = 30;

type TopicMapProps = {
  topics: Topic[];
  /** How many of the largest topics are highlighted, e.g. the ones in the table. */
  highlighted: number;
};

/** Each topic as a circle: size is its post count, distance is how different topics are. */
export function TopicMap({ topics, highlighted }: TopicMapProps) {
  const largest = Math.max(...topics.map((topic) => topic.posts));

  return (
    <Box
      component="ul"
      aria-label="Topic map"
      sx={{
        position: "relative",
        m: 0,
        p: 0,
        listStyle: "none",
        height: MAP_HEIGHT,
        borderRadius: tokens.radius.md,
        bgcolor: tokens.color.tableHeader,
        overflow: "hidden",
      }}
    >
      {topics.map((topic, index) => {
        // Area, not diameter, follows the post count, so big topics don't look bigger than they are.
        const diameter = Math.max(MIN_DIAMETER, MAX_DIAMETER * Math.sqrt(topic.posts / largest));
        return (
          <Box
            component="li"
            key={topic.id}
            aria-label={`Topic ${topic.id}: ${topic.keywords}, ${formatCount(topic.posts)} posts`}
            sx={{
              position: "absolute",
              left: `calc(${topic.x * 100}% - ${diameter / 2}px)`,
              top: `calc(${topic.y * 100}% - ${diameter / 2}px)`,
              width: diameter,
              height: diameter,
              borderRadius: "50%",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              bgcolor:
                index < highlighted
                  ? alpha(tokens.color.accent, 0.55)
                  : tokens.color.surfaceSecondary,
            }}
          >
            <Typography variant="label" component="span" sx={{ color: "text.primary" }}>
              {topic.id}
            </Typography>
          </Box>
        );
      })}
    </Box>
  );
}
