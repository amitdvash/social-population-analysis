import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../theme";
import { LoadingState } from "./LoadingState";

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <ThemeProvider theme={theme}>{children}</ThemeProvider>
);

test("announces that it is loading", () => {
  render(<LoadingState />, { wrapper });

  expect(screen.getByRole("status").textContent).toBe("Loading…");
});

test("the table variant adds three skeleton rows that screen readers skip", () => {
  const { container } = render(<LoadingState variant="table" />, { wrapper });

  expect(
    container.querySelectorAll('[aria-hidden="true"]:not(.MuiCircularProgress-root)'),
  ).toHaveLength(3);
});

test("the spinner variant has no skeleton rows", () => {
  const { container } = render(<LoadingState variant="spinner" />, { wrapper });

  expect(
    container.querySelectorAll('[aria-hidden="true"]:not(.MuiCircularProgress-root)'),
  ).toHaveLength(0);
});
