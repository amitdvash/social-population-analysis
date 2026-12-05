import Box from "@mui/material/Box";
import LinearProgress from "@mui/material/LinearProgress";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

const TRACK_HEIGHT = 6;

export type ProgressBarProps = {
  /** Whole percent, 0 to 100. */
  value: number;
  /** What the bar measures, e.g. "Authors scored"; also its accessible name. */
  label: string;
  /** Shown on the left above the bar instead of the label, e.g. "1,240 / 4,120 authors". */
  caption?: string;
  /** Shown on the right above the bar; the percent by default. */
  detail?: string;
};

/** The kit's Progress bar, with a line of text above it. */
export function ProgressBar({ value, label, caption, detail }: ProgressBarProps) {
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.xs, minWidth: 0 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", gap: tokens.space.sm }}>
        <Typography variant="small" sx={{ color: "text.secondary" }} noWrap>
          {caption ?? label}
        </Typography>
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          {detail ?? `${value}%`}
        </Typography>
      </Box>
      <LinearProgress
        variant="determinate"
        value={value}
        aria-label={label}
        sx={{
          height: TRACK_HEIGHT,
          borderRadius: tokens.radius.pill,
          bgcolor: tokens.color.surfaceSecondary,
          "& .MuiLinearProgress-bar": { borderRadius: tokens.radius.pill },
        }}
      />
    </Box>
  );
}
