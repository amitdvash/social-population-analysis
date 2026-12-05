import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

export type CalloutTone = "info" | "success" | "warning";

export type CalloutProps = {
  tone?: CalloutTone;
  children: React.ReactNode;
};

// The *-tint backgrounds have no MUI palette slot (see theme.ts), so they come from tokens.
const STYLES: Record<CalloutTone, { color: string; background: string }> = {
  info: { color: "text.primary", background: tokens.color.infoTint },
  success: { color: "success.main", background: tokens.color.successTint },
  warning: { color: "text.primary", background: tokens.color.warningTint },
};

/** A tinted note inside a page or form: where data goes, what something costs, a status. */
export function Callout({ tone = "info", children }: CalloutProps) {
  const style = STYLES[tone];
  return (
    <Box
      sx={{
        px: tokens.space.md,
        py: tokens.space.sm,
        borderRadius: tokens.radius.sm,
        bgcolor: style.background,
        color: style.color,
      }}
    >
      <Typography variant="body" component="div">
        {children}
      </Typography>
    </Box>
  );
}
