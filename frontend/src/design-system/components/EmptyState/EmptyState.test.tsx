import Button from "@mui/material/Button";
import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../theme";
import { EmptyState } from "./EmptyState";

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <ThemeProvider theme={theme}>{children}</ThemeProvider>
);

test("says what is empty and what to do about it", () => {
  const action = <Button variant="contained">Upload dataset</Button>;
  render(
    <EmptyState
      title="No datasets yet"
      description="Upload a dataset to start analysing it."
      action={action}
    />,
    { wrapper },
  );

  const status = screen.getByRole("status");
  expect(status.textContent).toContain("No datasets yet");
  expect(status.textContent).toContain("Upload a dataset to start analysing it.");
  expect(screen.getByRole("button", { name: "Upload dataset" })).toBeTruthy();
});

test("without an action, shows no button", () => {
  render(<EmptyState title="No runs" description="Nothing has run yet." />, { wrapper });

  expect(screen.queryByRole("button")).toBeNull();
});
