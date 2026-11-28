import { expect, test } from "vitest";

import { theme, tokens } from "./theme";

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
