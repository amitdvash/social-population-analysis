import Button from "@mui/material/Button";
import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme } from "../../theme";
import { PageHeader } from "./PageHeader";

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <ThemeProvider theme={theme}>{children}</ThemeProvider>
);

test("the title is the page's only h1, with the description under it", () => {
  render(<PageHeader title="Datasets" description="Posts and authors uploaded." />, { wrapper });

  const headings = screen.getAllByRole("heading", { level: 1 });
  expect(headings).toHaveLength(1);
  expect(headings[0].textContent).toBe("Datasets");
  expect(screen.getByText("Posts and authors uploaded.")).toBeTruthy();
});

test("without a description, only the title is shown", () => {
  const { container } = render(<PageHeader title="Datasets" />, { wrapper });

  expect(container.textContent).toBe("Datasets");
});

test("renders the page's action", () => {
  const action = <Button variant="contained">Upload dataset</Button>;
  render(<PageHeader title="Datasets" action={action} />, { wrapper });

  expect(screen.getByRole("button", { name: "Upload dataset" })).toBeTruthy();
});
