import { hexToRgb } from "@mui/material/styles";
import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import { tokens } from "../design-system/theme";
import { App } from "./App";

test("App applies MUI's baseline styles to the page", () => {
  render(<App />);

  expect(getComputedStyle(document.body).backgroundColor).toBe(hexToRgb(tokens.color.surface));
});

test("App provides the design-system theme, not MUI's default one", () => {
  render(<App />);

  // CssBaseline takes the body font from the theme, so this fails if the app is
  // rendered without the ThemeProvider: MUI's own default is Roboto/Helvetica.
  expect(getComputedStyle(document.body).fontFamily).toContain("Open Sans");
});
