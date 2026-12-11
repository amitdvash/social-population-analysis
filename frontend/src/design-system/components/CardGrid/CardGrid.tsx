import Box from "@mui/material/Box";

import { tokens } from "../../theme";

export type CardGridProps = {
  /** The desktop columns as CSS `grid-template-columns`, e.g. "repeat(3, 1fr)" or "2fr 3fr". */
  columns: string;
  children: React.ReactNode;
};

/** Cards side by side on a desktop, e.g. a row of stats; stacked in one column on a phone. */
export function CardGrid({ columns, children }: CardGridProps) {
  return (
    <Box
      sx={{
        display: "grid",
        // minmax(0, …) so a wide child, e.g. a table, scrolls inside its card on a phone.
        gridTemplateColumns: { xs: "minmax(0, 1fr)", md: columns },
        gap: tokens.space.md,
      }}
    >
      {children}
    </Box>
  );
}
