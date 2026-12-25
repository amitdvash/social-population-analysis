import Box from "@mui/material/Box";
import FormLabel from "@mui/material/FormLabel";
import LinearProgress from "@mui/material/LinearProgress";
import SvgIcon from "@mui/material/SvgIcon";
import Typography from "@mui/material/Typography";
import { useId, useState } from "react";

import { tokens } from "../../theme";

// The kit says "CSV, up to 10 GB".
const MAX_FILE_BYTES = 10 * 1000 ** 3;
const NOT_CSV = "This file isn't a CSV. Choose a .csv file.";
const TOO_LARGE = "This file is larger than 10 GB. Choose a smaller file.";

const LARGE_ICON_SIZE = 32;
const SMALL_ICON_SIZE = 20;
const TRACK_HEIGHT = 6;

const ICON_PATHS = {
  upload:
    "M18 15v3H6v-3H4v3c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2v-3zM7 9l1.41 1.41L11 7.83V16h2V7.83l2.59 2.58L17 9l-5-5z",
  file: "M14 2H6c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8zM6 20V4h7v5h5v11z",
  done: "M16.59 7.58 10 14.17l-3.59-3.58L5 12l5 5 8-8zM12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2m0 18c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8",
  error:
    "M11 15h2v2h-2zm0-8h2v6h-2zm.99-5C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2M12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8",
};

export type FileUploadProps = {
  /** Shown above the box, e.g. "Authors CSV"; also the file input's accessible name. */
  label: string;
  /** The chosen file, or null before one is chosen. */
  file: File | null;
  /** Called with a .csv file of at most 10 GB; other files show an error instead. */
  onFileChange: (file: File) => void;
  /** Bytes of `file` sent so far; shows the progress bar while it is set. */
  uploadedBytes?: number;
  /** An error from elsewhere (e.g. the server couldn't read the file); says how to fix it. */
  error?: string;
};

/** Bytes as the kit writes them: "1.2 MB", "740 MB", "1.2 GB". */
function formatBytes(bytes: number): string {
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  for (let unit = 0; ; unit += 1) {
    // Round before deciding the unit, so 999,600 bytes is "1.0 MB", not "1000 KB".
    const oneDecimal = unit > 0 && value < 10;
    const rounded = oneDecimal ? Math.round(value * 10) / 10 : Math.round(value);
    if (rounded < 1000 || unit === units.length - 1) {
      return `${oneDecimal && rounded < 10 ? rounded.toFixed(1) : rounded} ${units[unit]}`;
    }
    value /= 1000;
  }
}

function Icon({ path, size, color }: { path: string; size: number; color: string }) {
  return (
    <SvgIcon aria-hidden sx={{ fontSize: size, color }}>
      <path d={path} />
    </SvgIcon>
  );
}

/** The kit's File upload: drag a CSV onto the box or click it to browse. */
export function FileUpload({ label, file, onFileChange, uploadedBytes, error }: FileUploadProps) {
  const inputId = useId();
  const labelId = useId();
  const errorId = useId();
  const [isDragging, setIsDragging] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  // A new file or error from the page replaces this component's own error, so the
  // newest message wins. Reset during render, as React recommends over an effect.
  const [seen, setSeen] = useState({ file, error });
  if (seen.file !== file || seen.error !== error) {
    setSeen({ file, error });
    setFileError(null);
  }

  const isUploading = file !== null && uploadedBytes !== undefined;
  const shownError = fileError ?? error;
  const state = isDragging
    ? "dragOver"
    : shownError
      ? "error"
      : isUploading
        ? "uploading"
        : file
          ? "chosen"
          : "empty";

  function choose(chosen: File | undefined) {
    // A new file can't replace the one being uploaded.
    if (!chosen || isUploading) return;
    if (!chosen.name.toLowerCase().endsWith(".csv")) {
      setFileError(NOT_CSV);
    } else if (chosen.size > MAX_FILE_BYTES) {
      setFileError(TOO_LARGE);
    } else {
      setFileError(null);
      onFileChange(chosen);
    }
  }

  const showsFile = state === "uploading" || state === "chosen";

  return (
    <Box>
      <FormLabel id={labelId} htmlFor={inputId} sx={{ display: "block" }}>
        {label}
      </FormLabel>
      <Box
        component="label"
        htmlFor={inputId}
        onDragOver={(event: React.DragEvent) => {
          // Always prevented, or the browser would open a dropped file in the tab.
          event.preventDefault();
          if (isUploading) {
            event.dataTransfer.dropEffect = "none";
          } else {
            setIsDragging(true);
          }
        }}
        onDragLeave={(event: React.DragEvent) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setIsDragging(false);
          }
        }}
        onDrop={(event: React.DragEvent) => {
          event.preventDefault();
          setIsDragging(false);
          choose(event.dataTransfer.files[0]);
        }}
        sx={{
          position: "relative",
          display: "flex",
          flexDirection: "column",
          alignItems: showsFile ? "stretch" : "center",
          gap: tokens.space.sm,
          p: tokens.space.lg,
          borderRadius: tokens.radius.md,
          borderStyle: "dashed",
          borderWidth: state === "dragOver" ? 2 : 1,
          borderColor:
            state === "dragOver" ? "primary.main" : state === "error" ? "error.main" : "divider",
          bgcolor:
            state === "dragOver"
              ? tokens.color.accentTint
              : state === "error"
                ? tokens.color.errorTint
                : "background.paper",
          cursor: isUploading ? "default" : "pointer",
          "&:focus-within": { outline: `2px solid ${tokens.color.accent}`, outlineOffset: 2 },
        }}
      >
        <Box
          component="input"
          id={inputId}
          type="file"
          accept=".csv,text/csv"
          aria-labelledby={labelId}
          aria-invalid={state === "error"}
          aria-describedby={state === "error" ? errorId : undefined}
          disabled={isUploading}
          onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
            choose(event.target.files?.[0]);
            // Lets the same file be chosen again after an error.
            event.target.value = "";
          }}
          // Visually hidden but focusable, so the keyboard can open the file picker.
          sx={{ position: "absolute", width: "1px", height: "1px", opacity: 0, overflow: "hidden" }}
        />

        {showsFile && file ? (
          <>
            <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
              {state === "uploading" ? (
                <Icon path={ICON_PATHS.file} size={SMALL_ICON_SIZE} color="text.secondary" />
              ) : (
                <Icon path={ICON_PATHS.done} size={SMALL_ICON_SIZE} color="success.main" />
              )}
              <Typography variant="bodyStrong" sx={{ flex: 1, minWidth: 0 }} noWrap>
                {file.name}
              </Typography>
              <Typography
                variant="small"
                sx={{ color: state === "uploading" ? "text.secondary" : "success.main" }}
              >
                {state === "uploading"
                  ? `${formatBytes(uploadedBytes ?? 0)} of ${formatBytes(file.size)}`
                  : formatBytes(file.size)}
              </Typography>
            </Box>
            {state === "uploading" && (
              <LinearProgress
                variant="determinate"
                // Whole percents, so a screen reader says "62", not "61.666…".
                value={file.size ? Math.round(((uploadedBytes ?? 0) / file.size) * 100) : 0}
                aria-label={`Uploading ${file.name}`}
                sx={{
                  height: TRACK_HEIGHT,
                  borderRadius: tokens.radius.pill,
                  bgcolor: tokens.color.surfaceSecondary,
                  "& .MuiLinearProgress-bar": { borderRadius: tokens.radius.pill },
                }}
              />
            )}
          </>
        ) : (
          <>
            {state === "error" ? (
              <Icon path={ICON_PATHS.error} size={SMALL_ICON_SIZE} color="error.main" />
            ) : (
              <Icon
                path={ICON_PATHS.upload}
                size={LARGE_ICON_SIZE}
                color={state === "dragOver" ? "primary.main" : tokens.color.heading}
              />
            )}
            <Typography
              variant="bodyStrong"
              id={state === "error" ? errorId : undefined}
              role={state === "error" ? "alert" : undefined}
              sx={{ color: state === "error" ? "error.main" : tokens.color.heading }}
            >
              {state === "error"
                ? shownError
                : state === "dragOver"
                  ? "Drop the file to upload"
                  : "Drag a CSV file here, or browse"}
            </Typography>
            <Typography variant="small" sx={{ color: "text.secondary" }}>
              CSV, up to 10 GB
            </Typography>
          </>
        )}
      </Box>
    </Box>
  );
}
