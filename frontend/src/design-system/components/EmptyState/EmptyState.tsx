import Box from "@mui/material/Box";
import SvgIcon from "@mui/material/SvgIcon";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

export type EmptyStateProps = {
  title: string;
  description: string;
  /** What the user can do about it, usually the screen's primary button. */
  action?: React.ReactNode;
};

/** Shown instead of a list or table that has nothing to show yet. */
export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <Box
      role="status"
      sx={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        textAlign: "center",
        gap: tokens.space.sm,
        py: tokens.space["2xl"],
      }}
    >
      <SvgIcon aria-hidden sx={{ fontSize: 48, color: tokens.color.textSecondary }}>
        <path d="M19 3H4.99c-1.11 0-1.98.89-1.98 2L3 19c0 1.1.88 2 1.99 2H19c1.1 0 2-.9 2-2V5c0-1.11-.9-2-2-2zm0 12h-4c0 1.66-1.35 3-3 3s-3-1.34-3-3H4.99V5H19v10z" />
      </SvgIcon>
      <Typography variant="sectionTitle" sx={{ color: tokens.color.heading }}>
        {title}
      </Typography>
      <Typography variant="body" sx={{ color: "text.secondary" }}>
        {description}
      </Typography>
      {action && <Box sx={{ mt: tokens.space.sm }}>{action}</Box>}
    </Box>
  );
}
