import { createContext, useContext } from "react";

export type ToastTone = "success" | "info" | "warning" | "error";

export type ToastMessage = { tone: ToastTone; message: string };

export const ToastContext = createContext<((toast: ToastMessage) => void) | null>(null);

/** Shows a toast at the bottom-left; a new one replaces the one on screen. */
export function useToast(): (toast: ToastMessage) => void {
  const showToast = useContext(ToastContext);
  if (!showToast) throw new Error("useToast is used outside ToastProvider");
  return showToast;
}
