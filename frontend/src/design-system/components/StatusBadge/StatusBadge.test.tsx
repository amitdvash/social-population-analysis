import { ThemeProvider, hexToRgb } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme, tokens } from "../../theme";
import { StatusBadge, type Status } from "./StatusBadge";

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <ThemeProvider theme={theme}>{children}</ThemeProvider>
);

test.each<[Status, string]>([
  ["queued", "Queued"],
  ["running", "Running"],
  ["done", "Done"],
  ["doneWithSkipped", "Done with skipped"],
  ["failed", "Failed"],
])("status %s shows the label %s", (status, label) => {
  render(<StatusBadge status={status} />, { wrapper });

  expect(screen.getByText(label)).toBeTruthy();
});

test("a custom label replaces the default text", () => {
  render(<StatusBadge status="doneWithSkipped" label="Done · 37 skipped" />, { wrapper });

  expect(screen.getByText("Done · 37 skipped")).toBeTruthy();
  expect(screen.queryByText("Done with skipped")).toBeNull();
});

test("failed is error-coloured text on the error tint", () => {
  render(<StatusBadge status="failed" />, { wrapper });

  const badge = screen.getByText("Failed").parentElement!;
  expect(getComputedStyle(badge).color).toBe(hexToRgb(tokens.color.error));
  expect(getComputedStyle(badge).backgroundColor).toBe(hexToRgb(tokens.color.errorTint));
});
