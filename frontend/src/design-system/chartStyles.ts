import { tokens } from "./theme";

// Line dashes and bar patterns, so series stay apart without colour: in grayscale, in print
// and for readers who can't tell the colours apart. The figures of a paper draw the same ones.

export type LineDash = "solid" | "dashed" | "dotted" | "dashdot" | "longdash";
export type BarPattern = "solid" | "stripes" | "dots" | "crosshatch" | "horizontal";

/** The SVG stroke-dasharray of each dash, for a line 2 px wide with round caps. */
export const DASH_ARRAYS: Record<LineDash, string | undefined> = {
  solid: undefined,
  dashed: "6 4",
  // Round caps turn the short dashes into dots.
  dotted: "0.1 4",
  dashdot: "8 4 0.1 4",
  longdash: "14 5",
};

// The pattern is drawn in white, partly transparent, over the series colour, so the colour
// stays the series'.
export const PATTERN_INK_OPACITY = 0.6;
const PATTERN_INK = `${tokens.color.surface}${Math.round(PATTERN_INK_OPACITY * 255).toString(16)}`;
/** The repeat of each pattern, in px. */
export const PATTERN_SIZE = 6;

/** CSS for a box filled with `color` and `pattern`, e.g. a bar or a legend swatch. */
export function barPatternStyle(
  pattern: BarPattern,
  color: string,
): { backgroundColor: string; backgroundImage?: string; backgroundSize?: string } {
  const lines = (angle: number) =>
    `repeating-linear-gradient(${angle}deg, transparent 0 ${PATTERN_SIZE / 2}px, ${PATTERN_INK} ${PATTERN_SIZE / 2}px ${PATTERN_SIZE * 0.8}px)`;
  switch (pattern) {
    case "solid":
      return { backgroundColor: color };
    case "stripes":
      return { backgroundColor: color, backgroundImage: lines(45) };
    case "crosshatch":
      return { backgroundColor: color, backgroundImage: `${lines(45)}, ${lines(-45)}` };
    case "horizontal":
      return { backgroundColor: color, backgroundImage: lines(0) };
    case "dots":
      return {
        backgroundColor: color,
        backgroundImage: `radial-gradient(${PATTERN_INK} 1.2px, transparent 1.6px)`,
        backgroundSize: `${PATTERN_SIZE}px ${PATTERN_SIZE}px`,
      };
  }
}
