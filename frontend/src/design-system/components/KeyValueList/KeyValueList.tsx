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
        gridTemplateColumns: `${LABEL_WIDTH}px 1fr`,
        rowGap: tokens.space.sm,
        columnGap: tokens.space.md,
      }}
    >
      {items.map((item) => (
        <Box key={item.label} sx={{ display: "contents" }}>
          <Typography variant="body" component="dt" sx={{ color: "text.secondary" }}>
            {item.label}
          </Typography>
          <Typography variant="bodyStrong" component="dd" sx={{ m: 0 }}>
            {item.value}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
