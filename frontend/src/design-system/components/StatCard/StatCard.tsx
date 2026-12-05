import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

export type StatCardProps = {
  /** What the number counts, e.g. "Posts kept". */
  label: string;
  /** A count, shown with thousands separators, or text such as "30%" or "Free". */
  value: number | string;
  /** One line of context under the number, e.g. "95.5% of posts read". */
  caption?: string;
};

/** The kit's Card · Type=Stat: one number with a label, at the top of a detail page. */
export function StatCard({ label, value, caption }: StatCardProps) {
  return (
    <Box
      sx={{
        display: "flex",
        flexDirection: "column",
        gap: tokens.space.xs,
        px: tokens.space.lg,
        py: tokens.space.md,
        border: 1,
        borderColor: tokens.color.surfaceSecondary,
        borderRadius: tokens.radius.md,
        bgcolor: "background.paper",
      }}
    >
      <Typography variant="label" sx={{ color: "text.secondary" }}>
        {label}
      </Typography>
      {/* The Page title style, but not the page's h1. */}
      <Typography variant="pageTitle" component="p">
        {typeof value === "number" ? value.toLocaleString("en-US") : value}
      </Typography>
      {caption && (
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          {caption}
        </Typography>
      )}
    </Box>
  );
}
