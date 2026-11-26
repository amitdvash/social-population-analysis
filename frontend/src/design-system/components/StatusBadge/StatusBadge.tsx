import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

export type Status = "queued" | "running" | "done" | "doneWithSkipped" | "failed";

export type StatusBadgeProps = {
  status: Status;
  /** Replaces the default text, e.g. "Done · 37 skipped" or "Ingesting". */
  label?: string;
};

// The *-tint backgrounds have no MUI palette slot (see theme.ts), so they come from tokens.
const STYLES: Record<Status, { label: string; color: string; background: string }> = {
  queued: {
    label: "Queued",
    color: tokens.color.textSecondary,
    background: tokens.color.tableHeader,
  },
  running: { label: "Running", color: tokens.color.info, background: tokens.color.infoTint },
  done: { label: "Done", color: tokens.color.success, background: tokens.color.successTint },
  doneWithSkipped: {
    label: "Done with skipped",
    color: tokens.color.warning,
    background: tokens.color.warningTint,
  },
  failed: { label: "Failed", color: tokens.color.error, background: tokens.color.errorTint },
};

/** The state of a run or upload: a coloured pill whose text always names the state. */
export function StatusBadge({ status, label }: StatusBadgeProps) {
  const style = STYLES[status];
  return (
    <Box
      sx={{
        display: "inline-flex",
        alignItems: "center",
        gap: `${tokens.space.xs}px`,
        px: `${tokens.space.sm}px`,
        py: 0.25,
        borderRadius: `${tokens.radius.pill}px`,
        bgcolor: style.background,
        color: style.color,
      }}
    >
      <Box
        aria-hidden
        sx={{
          width: tokens.space.sm,
          height: tokens.space.sm,
          borderRadius: "50%",
          bgcolor: "currentColor",
        }}
      />
      <Typography variant="small" component="span" sx={{ fontWeight: "fontWeightMedium" }}>
        {label ?? style.label}
      </Typography>
    </Box>
  );
}
