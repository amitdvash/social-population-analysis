import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { ErrorState } from "./ErrorState";

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <ThemeProvider theme={theme}>{children}</ThemeProvider>
);

test("is an alert with the default title and the description", () => {
  render(<ErrorState description="The server didn't answer. Try again." onRetry={vi.fn()} />, {
    wrapper,
  });

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("Couldn't load this page");
  expect(alert.textContent).toContain("The server didn't answer. Try again.");
});

test("a custom title replaces the default", () => {
  render(<ErrorState title="Couldn't load runs" description="Try again." onRetry={vi.fn()} />, {
    wrapper,
  });

  expect(screen.getByRole("alert").textContent).toContain("Couldn't load runs");
  expect(screen.getByRole("alert").textContent).not.toContain("Couldn't load this page");
});

test("Try again calls onRetry", async () => {
  const onRetry = vi.fn();
  render(<ErrorState description="Try again." onRetry={onRetry} />, { wrapper });

  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(onRetry).toHaveBeenCalledTimes(1);
});

test("without onRetry there is no Try again", () => {
  render(<ErrorState description="This name is taken. Choose another." />, { wrapper });

  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});
