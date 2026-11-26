import { expect, test } from "vitest";

import { theme, tokens } from "./theme";

test("primary colour is the Figma accent, with dark text per the design rule", () => {
  expect(theme.palette.primary.main).toBe(tokens.color.accent);
  expect(theme.palette.primary.contrastText).toBe(tokens.color.text);
});

test("spacing maps the 6 Figma space tokens to positional arguments 1-6", () => {
  expect(theme.spacing(1)).toBe(`${tokens.space.xs}px`);
  expect(theme.spacing(3)).toBe(`${tokens.space.md}px`);
  expect(theme.spacing(6)).toBe(`${tokens.space["2xl"]}px`);
});

test("the 6 Figma text styles are defined as typography variants", () => {
  expect(theme.typography.pageTitle.fontSize).toBe(24);
  expect(theme.typography.bodyStrong.fontWeight).toBe(600);
  expect(theme.typography.label.textTransform).toBe("uppercase");
});

test("shape.borderRadius uses the Figma radius/sm token", () => {
  expect(theme.shape.borderRadius).toBe(tokens.radius.sm);
});
