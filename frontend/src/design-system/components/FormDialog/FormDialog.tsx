import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import Typography from "@mui/material/Typography";
import { useId, useState } from "react";

import { tokens } from "../../theme";

const DIALOG_WIDTH = 480;

export type FormDialogProps = {
  open: boolean;
  title: string;
  /** One or two sentences under the title. */
  description?: string;
  children?: React.ReactNode;
  /** Says what the confirm button does, e.g. "Create project". */
  confirmLabel: string;
  cancelLabel?: string;
  confirmDisabled?: boolean;
  /** Red confirm button, for an action that removes something. */
  destructive?: boolean;
  /** The dialog stays open, with its buttons disabled, until this settles. */
  onConfirm: () => void | Promise<void>;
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

  async function confirm() {
    setIsConfirming(true);
    try {
      await onConfirm();
    } finally {
      setIsConfirming(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={isConfirming ? undefined : onCancel}
      aria-labelledby={titleId}
      slotProps={{
        paper: {
          sx: {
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
      <Typography variant="sectionTitle" id={titleId}>
        {title}
      </Typography>
      {description && <Typography variant="body">{description}</Typography>}
      {children}
      <Box sx={{ display: "flex", justifyContent: "flex-end", gap: tokens.space.sm }}>
        <Button variant="outlined" disabled={isConfirming} onClick={onCancel}>
          {cancelLabel}
        </Button>
        <Button
          variant="contained"
          color={destructive ? "error" : "primary"}
          disabled={confirmDisabled || isConfirming}
          onClick={confirm}
        >
          {confirmLabel}
        </Button>
      </Box>
    </Dialog>
  );
}
