import { expect, test } from "vitest";

import { barPatternStyle, type BarPattern } from "./chartStyles";
import { tokens } from "./theme";

test("every pattern keeps the series colour underneath, and solid has no pattern", () => {
  const patterns: BarPattern[] = ["solid", "stripes", "dots", "crosshatch", "horizontal"];
  for (const pattern of patterns) {
    expect(barPatternStyle(pattern, tokens.color.accent).backgroundColor).toBe(tokens.color.accent);
  }
  expect(barPatternStyle("solid", tokens.color.accent).backgroundImage).toBeUndefined();
  expect(barPatternStyle("crosshatch", tokens.color.accent).backgroundImage).toContain("-45deg");
});
