import Button from "@mui/material/Button";
import { createTheme, hexToRgb, ThemeProvider } from "@mui/material/styles";
import Typography from "@mui/material/Typography";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { theme, tokens } from "./theme";

test("page and section titles are the heading colour without the component asking for it", () => {
  render(
    <ThemeProvider theme={theme}>
      <Typography variant="pageTitle">A page</Typography>
      <Typography variant="sectionTitle">A section</Typography>
    </ThemeProvider>,
  );

  const heading = hexToRgb(tokens.color.heading);
  expect(getComputedStyle(screen.getByText("A page")).color).toBe(heading);
  expect(getComputedStyle(screen.getByText("A section")).color).toBe(heading);
});

test("body text keeps the normal text colour", () => {
  render(
    <ThemeProvider theme={theme}>
      <Typography variant="body">Some text</Typography>
    </ThemeProvider>,
  );

  expect(getComputedStyle(screen.getByText("Some text")).color).not.toBe(
    hexToRgb(tokens.color.heading),
  );
});

test("a button's text is the Body strong style, so it follows if Body strong changes", () => {
  const changed = createTheme(theme, { typography: { bodyStrong: { fontSize: 17 } } });
  render(
    <ThemeProvider theme={changed}>
      <Button>Save</Button>
    </ThemeProvider>,
  );

  expect(getComputedStyle(screen.getByRole("button")).fontSize).toBe("17px");
});

test("a contained button is orange with dark text", () => {
  render(
    <ThemeProvider theme={theme}>
      <Button variant="contained">Save</Button>
    </ThemeProvider>,
  );

  const button = getComputedStyle(screen.getByRole("button"));
  expect(button.backgroundColor).toBe(hexToRgb(tokens.color.accent));
  expect(button.color).toBe(hexToRgb(tokens.color.text));
});
