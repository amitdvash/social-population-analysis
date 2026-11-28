import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../theme";
import { StatCard } from "./StatCard";

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <ThemeProvider theme={theme}>{children}</ThemeProvider>
);

test("shows the label, the number with thousands separators, and the caption", () => {
  render(<StatCard label="Posts kept" value={3104552} caption="of 3,250,018 read" />, {
    wrapper,
  });

  expect(screen.getByText("Posts kept")).toBeTruthy();
  expect(screen.getByText("3,104,552")).toBeTruthy();
  expect(screen.getByText("of 3,250,018 read")).toBeTruthy();
});

test("the number isn't a heading, so the page keeps a single h1", () => {
  render(<StatCard label="Posts kept" value={12} />, { wrapper });

  expect(screen.queryByRole("heading")).toBeNull();
});
