import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

// The label column in the Figma summaries and run parameters.
const LABEL_WIDTH = 140;

export type KeyValueListProps = {
  items: { label: string; value: React.ReactNode }[];
};

/** Label and value pairs, e.g. a run's summary or parameters. */
export function KeyValueList({ items }: KeyValueListProps) {
  return (
    <Box
      component="dl"
      sx={{
        m: 0,
        display: "grid",
        // On a phone the label sits above its value, so a long value keeps the full width.
        gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: `${LABEL_WIDTH}px minmax(0, 1fr)` },
        rowGap: { xs: tokens.space.xs, sm: tokens.space.sm },
        columnGap: tokens.space.md,
      }}
    >
      {items.map((item, index) => (
        // Labels can repeat, e.g. two events in a run's history in the same minute.
        <Box key={index} sx={{ display: "contents" }}>
          <Typography variant="body" component="dt" sx={{ color: "text.secondary" }}>
            {item.label}
          </Typography>
          <Typography
            variant="bodyStrong"
            component="dd"
            sx={{ m: 0, overflowWrap: "anywhere", mb: { xs: tokens.space.sm, sm: 0 } }}
          >
            {item.value}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
