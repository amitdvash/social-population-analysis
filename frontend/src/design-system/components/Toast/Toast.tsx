import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import Snackbar, { type SnackbarCloseReason } from "@mui/material/Snackbar";
import SvgIcon from "@mui/material/SvgIcon";
import Typography from "@mui/material/Typography";
import { useCallback, useState } from "react";

import { tokens } from "../../theme";
import { ToastContext, type ToastMessage, type ToastTone } from "./useToast";

const TOAST_WIDTH = 400;
const HIDE_AFTER_MS = 5000;

const ICONS: Record<ToastTone, string> = {
  success:
    "M16.59 7.58 10 14.17l-3.59-3.58L5 12l5 5 8-8zM12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2m0 18c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8",
  info: "M11 7h2v2h-2zm0 4h2v6h-2zm1-9C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2m0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8",
  warning: "M12 5.99 19.53 19H4.47zM12 2 1 21h22zm1 14h-2v2h2zm0-6h-2v4h2z",
  error:
    "M11 15h2v2h-2zm0-8h2v6h-2zm.99-5C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8z",
};

export type ToastProps = ToastMessage & { onClose: () => void };

/** The kit's Toast: what happened and what to do next, with the tone's colour on the left. */
export function Toast({ tone, message, onClose }: ToastProps) {
  const color = `${tone}.main`;
  return (
    <Box
      role={tone === "error" ? "alert" : "status"}
      sx={{
        display: "flex",
        alignItems: "center",
        gap: tokens.space.sm,
        width: { xs: "100%", sm: TOAST_WIDTH },
        px: tokens.space.md,
        py: tokens.space.sm,
        bgcolor: "background.paper",
        borderLeft: 4,
        borderColor: color,
        borderRadius: tokens.radius.md,
        boxShadow: tokens.shadow.raised,
      }}
    >
      <SvgIcon aria-hidden sx={{ fontSize: 20, color }}>
        <path d={ICONS[tone]} />
      </SvgIcon>
      <Typography variant="body" sx={{ flex: 1 }}>
        {message}
      </Typography>
      <IconButton aria-label="Close" size="small" onClick={onClose}>
        <SvgIcon sx={{ fontSize: 18 }}>
          <path d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z" />
        </SvgIcon>
      </IconButton>
    </Box>
  );
}

/** Lets any page show a toast with `useToast()`. Errors stay until closed; the rest go after 5 s. */
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toast, setToast] = useState<(ToastMessage & { id: number }) | null>(null);
  const [isOpen, setIsOpen] = useState(false);
  const showToast = useCallback((next: ToastMessage) => {
    setToast((current) => ({ ...next, id: (current?.id ?? 0) + 1 }));
    setIsOpen(true);
  }, []);
  const close = () => setIsOpen(false);

  return (
    <ToastContext value={showToast}>
      {children}
      {toast && (
        <Snackbar
          // A new key restarts the 5 s timer when one toast replaces another.
          key={toast.id}
          open={isOpen}
          anchorOrigin={{ vertical: "bottom", horizontal: "left" }}
          autoHideDuration={toast.tone === "error" ? null : HIDE_AFTER_MS}
          // A click elsewhere on the page doesn't count as reading the message.
          onClose={(_event, reason: SnackbarCloseReason) => reason !== "clickaway" && close()}
          // Kept on screen until it has slid out.
          slotProps={{ transition: { onExited: () => setToast(null) } }}
        >
          {/* The transition sets a ref and a style on its child, which Box takes. */}
          <Box>
            <Toast tone={toast.tone} message={toast.message} onClose={close} />
          </Box>
        </Snackbar>
      )}
    </ToastContext>
  );
}
