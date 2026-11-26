import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import SvgIcon from "@mui/material/SvgIcon";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

export type ErrorStateProps = {
  title?: string;
  /** What failed and what the user can do about it. */
  description: string;
  onRetry: () => void;
};

/** Shown when a screen's data could not be loaded. */
export function ErrorState({
  title = "Couldn't load this page",
  description,
  onRetry,
}: ErrorStateProps) {
  return (
    <Box
      role="alert"
      sx={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        textAlign: "center",
        gap: tokens.space.sm,
        py: tokens.space["2xl"],
      }}
    >
      <SvgIcon aria-hidden sx={{ fontSize: 48, color: "error.main" }}>
        <path d="M11 15h2v2h-2zm0-8h2v6h-2zm.99-5C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8z" />
      </SvgIcon>
      <Typography variant="sectionTitle" sx={{ color: tokens.color.heading }}>
        {title}
      </Typography>
      <Typography variant="body" sx={{ color: "text.secondary" }}>
        {description}
      </Typography>
      <Button variant="outlined" onClick={onRetry} sx={{ mt: tokens.space.sm }}>
        Try again
      </Button>
    </Box>
  );
}
