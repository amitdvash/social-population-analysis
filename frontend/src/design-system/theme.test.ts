import Button from "@mui/material/Button";
import OutlinedInput from "@mui/material/OutlinedInput";
import { ThemeProvider } from "@mui/material/styles";
import { render } from "@testing-library/react";
import { createElement } from "react";
import { expect, test } from "vitest";

import { POPULATION_COLORS, theme, tokens } from "./theme";

// Checked in on purpose: a changed value fails here, so a typo in a hex is a visible
// diff in review. After a deliberate change in Figma, update it with `npm test -- -u`.
test("the tokens match the checked-in snapshot", () => {
  expect(tokens).toMatchSnapshot();
});

test("primary colour is the Figma accent, with dark text per the design rule", () => {
  expect(theme.palette.primary.main).toBe(tokens.color.accent);
  expect(theme.palette.primary.contrastText).toBe(tokens.color.text);
});

test("spacing uses the 8 px grid, so every space token is a whole or half step", () => {
  expect(theme.spacing(0.5)).toBe(tokens.space.xs);
  expect(theme.spacing(1)).toBe(tokens.space.sm);
  expect(theme.spacing(2)).toBe(tokens.space.md);
  expect(theme.spacing(3)).toBe(tokens.space.lg);
  expect(theme.spacing(4)).toBe(tokens.space.xl);
  expect(theme.spacing(5)).toBe(tokens.space["2xl"]);
});

test("spacing handles the fractional factors MUI's own components use", () => {
  expect(theme.spacing(0.5)).toBe("4px");
  expect(theme.spacing(4.5)).toBe("36px");
  expect(theme.spacing(-0.75)).toBe("-6px");
});

test("the 6 Figma text styles are defined as typography variants", () => {
  expect(theme.typography.pageTitle.fontSize).toBe(24);
  expect(theme.typography.bodyStrong.fontWeight).toBe(600);
  expect(theme.typography.label.textTransform).toBe("uppercase");
});

test("shape.borderRadius uses the Figma radius/sm token", () => {
  expect(theme.shape.borderRadius).toBe(tokens.radius.sm);
});

test("the Danger button's hover colour is the Figma error-dark token", () => {
  expect(theme.palette.error.dark).toBe(tokens.color.errorDark);
});

test("below the md breakpoint, buttons are touch-sized and inputs too large for iOS to zoom", () => {
  render(
    createElement(
      ThemeProvider,
      { theme },
      createElement(Button, null, "Save"),
      createElement(OutlinedInput),
    ),
  );

  // jsdom doesn't apply media queries, so check the rules the theme ships with.
  const css = Array.from(document.querySelectorAll("style"))
    .map((style) => style.textContent)
    .join("");
  const phone = String.raw`@media \(max-width:899.95px\)\{[^}]*`;
  expect(css).toMatch(new RegExp(`${phone}min-height:44px`));
  expect(css).toMatch(new RegExp(`${phone}font-size:16px`));
});

/** WCAG 2 relative luminance of a #rrggbb colour. */
function luminance(hex: string): number {
  const channels = [1, 3, 5].map((start) => Number.parseInt(hex.slice(start, start + 2), 16) / 255);
  const [red, green, blue] = channels.map((value) =>
    value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

const contrastOnWhite = (hex: string) => 1.05 / (luminance(hex) + 0.05);

test("every population colour, and the unassigned one, has at least 3:1 contrast on white", () => {
  for (const color of [...POPULATION_COLORS, tokens.color.unassignedPopulation]) {
    expect(contrastOnWhite(color), color).toBeGreaterThanOrEqual(3);
  }
});

test("the population colours differ in lightness, so they stay apart in grayscale", () => {
  const lightness = [...POPULATION_COLORS, tokens.color.unassignedPopulation]
    .map(luminance)
    .sort((first, second) => first - second);
  for (let index = 1; index < lightness.length; index += 1) {
    // About 9 L* apart; in luminance at least 0.03 in this range.
    expect(lightness[index] - lightness[index - 1]).toBeGreaterThanOrEqual(0.03);
  }
});
