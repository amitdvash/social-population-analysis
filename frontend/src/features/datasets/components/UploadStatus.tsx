import Box from "@mui/material/Box";
import LinearProgress from "@mui/material/LinearProgress";
import Typography from "@mui/material/Typography";

import { tokens } from "../../../design-system/theme";
import { useUploadProgress, type UploadProgress } from "../uploads";

// Wide enough to read the bar at a glance, narrow enough to leave the top bar its links.
const BAR_WIDTH = 64;

function UploadChip({ name, percent, isConverting }: UploadProgress) {
  // A status region announces every change of its name, so the name says only the phase;
  // the percent is for the eye.
  const phase = isConverting ? `Converting ${name}` : `Uploading ${name}`;

  return (
    <Box
      role="status"
      aria-label={phase}
      sx={{
        display: "flex",
        alignItems: "center",
        minWidth: 0,
        gap: tokens.space.sm,
        px: tokens.space.sm,
        py: tokens.space.xs,
        borderRadius: tokens.radius.pill,
        bgcolor: tokens.color.topbarControl,
      }}
    >
      <Typography
        aria-hidden
        variant="small"
        component="span"
        sx={{
          color: "inherit",
          minWidth: 0,
          overflow: "hidden",
          textOverflow: "ellipsis",
          whiteSpace: "nowrap",
          display: { xs: "none", sm: "inline" },
        }}
      >
        {isConverting ? `${phase}…` : `${phase} · ${percent}%`}
      </Typography>
      <LinearProgress
        aria-hidden
        variant={isConverting ? "indeterminate" : "determinate"}
        value={percent}
        sx={{ width: BAR_WIDTH, flexShrink: 0, borderRadius: tokens.radius.pill }}
      />
    </Box>
  );
}

/** The top bar's view of the dataset uploads in progress; nothing while there are none. */
export function UploadStatus() {
  const uploads = useUploadProgress();
  if (uploads.length === 0) return null;
  return (
    <Box sx={{ display: "flex", minWidth: 0, gap: tokens.space.sm }}>
      {uploads.map((upload) => (
        <UploadChip key={upload.id} {...upload} />
      ))}
    </Box>
  );
}
