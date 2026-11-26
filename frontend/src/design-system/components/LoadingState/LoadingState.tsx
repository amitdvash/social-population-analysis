import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

const SPINNER_SIZE = 36;
const SKELETON_ROW_HEIGHT = 12;
// Widths from the Figma State block: two full rows and a shorter, centred third.
const SKELETON_ROW_WIDTHS = ["100%", "100%", "70%"];

export type LoadingStateProps = {
  /** `table` adds skeleton rows under the spinner; `spinner` alone is for short waits. */
  variant?: "table" | "spinner";
};

/** Shown while a screen's data is loading. */
export function LoadingState({ variant = "spinner" }: LoadingStateProps) {
  return (
    <Box
      role="status"
      sx={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: tokens.space.md,
        py: tokens.space.xl,
      }}
    >
      <Box sx={{ position: "relative", width: SPINNER_SIZE, height: SPINNER_SIZE }}>
        <CircularProgress
          variant="determinate"
          value={100}
          size={SPINNER_SIZE}
          aria-hidden
          sx={{ position: "absolute", color: "primary.light" }}
        />
        <CircularProgress size={SPINNER_SIZE} aria-hidden sx={{ position: "absolute" }} />
      </Box>
      <Typography variant="sectionTitle" sx={{ color: tokens.color.heading }}>
        Loading…
      </Typography>
      {variant === "table" && (
        <Box
          aria-hidden
          sx={{
            width: "100%",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: tokens.space.sm,
          }}
        >
          {SKELETON_ROW_WIDTHS.map((width, index) => (
            <Box
              key={index}
              sx={{
                width,
                height: SKELETON_ROW_HEIGHT,
                borderRadius: tokens.radius.pill,
                bgcolor: tokens.color.tableHeader,
              }}
            />
          ))}
        </Box>
      )}
    </Box>
  );
}
