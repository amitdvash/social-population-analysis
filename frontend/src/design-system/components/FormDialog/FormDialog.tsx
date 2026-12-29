import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import { useTheme } from "@mui/material/styles";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import { useId, useState } from "react";

import { tokens } from "../../theme";

const DIALOG_WIDTH = 480;

export type FormDialogProps = {
  open: boolean;
  title: string;
  /** One or two sentences under the title. */
  description?: string;
  children?: React.ReactNode;
  /**
   * Says what the confirm button does, e.g. "Create project". Without it the dialog has only its
   * cancel button, for one whose rows act by themselves.
   */
  confirmLabel?: string;
  cancelLabel?: string;
  confirmDisabled?: boolean;
  /** Red confirm button, for an action that removes something. */
  destructive?: boolean;
  /** The dialog stays open, with its buttons disabled, until this settles. */
  onConfirm?: () => void | Promise<void>;
  onCancel: () => void;
};

/** The kit's Dialog: a title, a short explanation, fields, then Cancel and the action. */
export function FormDialog({
  open,
  title,
  description,
  children,
  confirmLabel,
  cancelLabel = "Cancel",
  confirmDisabled,
  destructive,
  onConfirm,
  onCancel,
}: FormDialogProps) {
  const titleId = useId();
  const [isConfirming, setIsConfirming] = useState(false);
  const isPhone = useMediaQuery(useTheme().breakpoints.down("sm"), { noSsr: true });

  async function confirm() {
    setIsConfirming(true);
    try {
      await onConfirm?.();
    } finally {
      setIsConfirming(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={isConfirming ? undefined : onCancel}
      aria-labelledby={titleId}
      fullScreen={isPhone}
      slotProps={{
        paper: {
          sx: isPhone
            ? {
                gap: tokens.space.md,
                pt: `max(${tokens.space.lg}, env(safe-area-inset-top))`,
                pb: `max(${tokens.space.lg}, env(safe-area-inset-bottom))`,
                pl: `max(${tokens.space.md}, env(safe-area-inset-left))`,
                pr: `max(${tokens.space.md}, env(safe-area-inset-right))`,
              }
            : {
                width: DIALOG_WIDTH,
                m: tokens.space.md,
                p: tokens.space.lg,
                gap: tokens.space.md,
                borderRadius: tokens.radius.lg,
                boxShadow: tokens.shadow.raised,
              },
        },
      }}
    >
      <Typography variant="sectionTitle" id={titleId} sx={{ overflowWrap: "anywhere" }}>
        {title}
      </Typography>
      {description && <Typography variant="body">{description}</Typography>}
      {children}
      {/* A full-screen dialog keeps its buttons at the bottom, within reach of the thumb. */}
      <Box
        sx={{
          display: "flex",
          justifyContent: "flex-end",
          gap: tokens.space.sm,
          mt: isPhone ? "auto" : undefined,
        }}
      >
        <Button variant="outlined" disabled={isConfirming} onClick={onCancel}>
          {cancelLabel}
        </Button>
        {confirmLabel && (
          <Button
            variant="contained"
            color={destructive ? "error" : "primary"}
            disabled={confirmDisabled || isConfirming}
            onClick={confirm}
          >
            {confirmLabel}
          </Button>
        )}
      </Box>
    </Dialog>
  );
}
