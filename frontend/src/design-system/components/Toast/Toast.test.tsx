import Button from "@mui/material/Button";
import { ThemeProvider } from "@mui/material/styles";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { ToastProvider } from "./Toast";
import { useToast, type ToastMessage } from "./useToast";

function ShowButton({ toast }: { toast: ToastMessage }) {
  const showToast = useToast();
  return <Button onClick={() => showToast(toast)}>Show {toast.tone}</Button>;
}

function renderWith(...toasts: ToastMessage[]) {
  render(
    <ThemeProvider theme={theme}>
      <ToastProvider>
        {toasts.map((toast) => (
          <ShowButton key={toast.tone} toast={toast} />
        ))}
      </ToastProvider>
    </ThemeProvider>,
  );
}

const uploaded: ToastMessage = { tone: "success", message: "Dataset uploaded." };
const failed: ToastMessage = { tone: "error", message: "Upload failed. Try again." };

afterEach(() => vi.useRealTimers());

test("a toast disappears by itself after 5 seconds", () => {
  vi.useFakeTimers();
  renderWith(uploaded);

  act(() => screen.getByRole("button", { name: "Show success" }).click());
  expect(screen.getByRole("status").textContent).toBe("Dataset uploaded.");

  act(() => vi.advanceTimersByTime(4900));
  expect(screen.queryByText("Dataset uploaded.")).toBeTruthy();
  act(() => vi.advanceTimersByTime(200));
  // The slide-out starts only once the toast has closed.
  act(() => vi.advanceTimersByTime(1000));
  expect(screen.queryByText("Dataset uploaded.")).toBeNull();
});

test("an error toast stays until the user closes it", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  renderWith(failed);

  act(() => screen.getByRole("button", { name: "Show error" }).click());
  act(() => vi.advanceTimersByTime(60_000));
  expect(screen.getByRole("alert").textContent).toBe("Upload failed. Try again.");

  await userEvent.click(screen.getByRole("button", { name: "Close" }));
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
});

test("a new toast replaces the one on screen", async () => {
  renderWith(uploaded, failed);

  await userEvent.click(screen.getByRole("button", { name: "Show success" }));
  await userEvent.click(screen.getByRole("button", { name: "Show error" }));

  expect(screen.queryByText("Dataset uploaded.")).toBeNull();
  expect(screen.getByText("Upload failed. Try again.")).toBeTruthy();
});
