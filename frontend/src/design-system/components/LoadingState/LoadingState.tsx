import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

const SKELETON_ROWS = 3;
const SKELETON_ROW_HEIGHT = 37;

export type LoadingStateProps = {
  /** `table` adds skeleton rows under the spinner; `spinner` alone is for short waits. */
  variant?: "table" | "spinner";
};

/** Shown while a screen's data is loading. */
export function LoadingState({ variant = "spinner" }: LoadingStateProps) {
  return (
    <Box role="status" sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <Box
        sx={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: tokens.space.sm,
          py: tokens.space.lg,
        }}
      >
        <CircularProgress size={24} aria-hidden />
        <Typography variant="body" sx={{ color: "text.secondary" }}>
          Loading…
        </Typography>
      </Box>
      {variant === "table" &&
        Array.from({ length: SKELETON_ROWS }, (_, index) => (
          <Box
            key={index}
            aria-hidden
            sx={{
              height: SKELETON_ROW_HEIGHT,
              borderRadius: tokens.radius.sm,
              bgcolor: tokens.color.tableHeader,
            }}
          />
        ))}
    </Box>
  );
}
