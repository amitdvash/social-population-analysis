import {
  DASH_ARRAYS,
  linePath,
  lonePoints,
  PATTERN_INK_OPACITY,
  type BarPattern,
  type LineDash,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { chartTicks, type ChartSpec, type Figure } from "./chartSpec";

/** A journal's single or double column, in inches. */
export type FigureWidth = 3.5 | 7;

export const POINTS_PER_INCH = 72;
const FONT_FAMILY = "Arial, Helvetica, sans-serif";
// Arial's average character width, as a share of its size: text is measured without a
// browser, so a figure is the same wherever it is made.
const CHARACTER_WIDTH = 0.56;
const LINE_HEIGHT = 1.3;
const MARGIN = 6;
const GAP = 6;
const TICK_GAP = 3;
const PLOT_INSET = 4;
const LINE_WIDTH = 1.25;
const POINT_RADIUS = 1.6;
const SWATCH = 7;
// Long enough to show a whole long dash and its gap, as on screen.
const LINE_SWATCH = 20;
const MAX_BAR_SHARE = 0.8;
const MAX_BAR_WIDTH = 14;
// How far apart, as a share of their size, turned labels must be not to touch: a line's height.
const LABEL_SPACING = 1.1;

/** Type and plot sizes, in points, for each width. */
const SIZES: Record<FigureWidth, { font: number; plotHeight: number }> = {
  3.5: { font: 7, plotHeight: 72 },
  7: { font: 8, plotHeight: 96 },
};

const textWidth = (text: string, size: number) => text.length * size * CHARACTER_WIDTH;

const escapeXml = (text: string) =>
  text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

/** Numbers short enough to read, exact enough to draw. */
const pt = (value: number) => String(Math.round(value * 100) / 100);

/** Words in lines of at most `width` points. */
function wrap(text: string, width: number, size: number): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of text.split(" ")) {
    const next = line ? `${line} ${word}` : word;
    if (line && textWidth(next, size) > width) {
      lines.push(line);
      line = word;
    } else {
      line = next;
    }
  }
  return line ? [...lines, line] : lines;
}

type TextOptions = {
  size: number;
  anchor?: "start" | "middle" | "end";
  bold?: boolean;
  color?: string;
  rotate?: number;
};

function text(x: number, y: number, content: string, options: TextOptions): string {
  const { size, anchor = "start", bold = false, color = tokens.color.text, rotate } = options;
  const transform = rotate ? ` transform="rotate(${rotate} ${pt(x)} ${pt(y)})"` : "";
  return `<text x="${pt(x)}" y="${pt(y)}" font-size="${size}"${
    bold ? ' font-weight="bold"' : ""
  } text-anchor="${anchor}" fill="${color}"${transform}>${escapeXml(content)}</text>`;
}

/** A chart's label, "(a)" to "(z)" and then "(aa)", so 27 charts each have their own. */
export function panelLetter(index: number): string {
  const letter = (value: number) => String.fromCharCode(97 + value);
  return index < 26 ? letter(index) : letter(Math.floor(index / 26) - 1) + letter(index % 26);
}

type Drawn = { svg: string; height: number };

/** The dash of a line `width` points wide; the screen's are for lines 2 px wide. */
function dashArray(dash: LineDash | undefined, width: number): string {
  const array = dash ? DASH_ARRAYS[dash] : undefined;
  if (!array) return "";
  const scaled = array
    .split(" ")
    .map((length) => pt((Number(length) * width) / 2))
    .join(" ");
  return ` stroke-dasharray="${scaled}"`;
}

// A pattern's cell, in points, and its white ink over the series colour, as on screen.
const PATTERN_CELL = 3;
const PATTERN_INK = `stroke="${tokens.color.surface}" stroke-opacity="${PATTERN_INK_OPACITY}"`;

/** The figure's fills that have a pattern, each an SVG <pattern> by colour and pattern. */
class PatternFills {
  private readonly defs = new Map<string, string>();

  /** The fill attribute value of `color` with `pattern`: the colour itself when solid. */
  fill(color: string, pattern: BarPattern | undefined): string {
    if (!pattern || pattern === "solid") return color;
    const id = `pattern-${pattern}-${color.replace("#", "")}`;
    if (!this.defs.has(id)) this.defs.set(id, patternDef(id, color, pattern));
    return `url(#${id})`;
  }

  svg(): string {
    return this.defs.size ? `<defs>${[...this.defs.values()].join("")}</defs>` : "";
  }
}

function patternDef(id: string, color: string, pattern: Exclude<BarPattern, "solid">): string {
  const cell = PATTERN_CELL;
  const line = (x1: number, y1: number, x2: number, y2: number) =>
    `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" ${PATTERN_INK} stroke-width="0.9"/>`;
  const marks = {
    stripes: line(0, cell, cell, 0),
    crosshatch: line(0, cell, cell, 0) + line(0, 0, cell, cell),
    horizontal: line(0, cell / 2, cell, cell / 2),
    dots: `<circle cx="${cell / 2}" cy="${cell / 2}" r="0.6" fill="${tokens.color.surface}" fill-opacity="${PATTERN_INK_OPACITY}"/>`,
  }[pattern];
  return `<pattern id="${id}" width="${cell}" height="${cell}" patternUnits="userSpaceOnUse"><rect width="${cell}" height="${cell}" fill="${color}"/>${marks}</pattern>`;
}

function drawLegend(
  figure: Figure,
  width: number,
  size: number,
  y: number,
  fills: PatternFills,
): Drawn {
  const kind = figure.charts[0]?.kind ?? "line";
  const swatchWidth = kind === "line" ? LINE_SWATCH : SWATCH;
  const parts: string[] = [];
  let x = MARGIN;
  let row = 0;
  const rowHeight = size * LINE_HEIGHT;
  for (const item of figure.legend) {
    const itemWidth = swatchWidth + 3 + textWidth(item.label, size) + 8;
    if (x > MARGIN && x + itemWidth > width - MARGIN) {
      x = MARGIN;
      row += 1;
    }
    const middle = y + row * rowHeight + rowHeight / 2;
    parts.push(
      kind === "line"
        ? `<line x1="${pt(x)}" x2="${pt(x + LINE_SWATCH)}" y1="${pt(middle)}" y2="${pt(middle)}" stroke="${item.color}" stroke-width="${LINE_WIDTH * 1.5}" stroke-linecap="round"${dashArray(item.dash, LINE_WIDTH * 1.5)}/>`
        : `<rect x="${pt(x)}" y="${pt(middle - SWATCH / 2)}" width="${SWATCH}" height="${SWATCH}" fill="${fills.fill(item.color, item.pattern)}"/>`,
      text(x + swatchWidth + 3, middle + size * 0.35, item.label, { size }),
    );
    x += itemWidth;
  }
  return { svg: parts.join(""), height: figure.legend.length ? (row + 1) * rowHeight : 0 };
}

function drawChart(
  spec: ChartSpec,
  panel: string,
  width: number,
  sizes: { font: number; plotHeight: number },
  top: number,
  fills: PatternFills,
): Drawn {
  const size = sizes.font;
  const parts: string[] = [
    text(MARGIN, top + size, `(${panel}) ${spec.title}`, { size, bold: true }),
  ];
  const ticks = chartTicks(spec);
  const axisWidth = Math.max(...ticks.map((tick) => textWidth(tick.label, size))) + TICK_GAP;
  const plotLeft = MARGIN + axisWidth;
  const plotWidth = width - MARGIN - plotLeft;
  const plotTop = top + size * LINE_HEIGHT + GAP;
  const plotHeight = sizes.plotHeight;
  const range = spec.max - spec.min || 1;
  const yOf = (value: number) =>
    plotTop +
    plotHeight -
    ((Math.min(Math.max(value, spec.min), spec.max) - spec.min) / range) * plotHeight;

  for (const tick of ticks) {
    const y = yOf(tick.value);
    const color = tick.value === spec.min ? tokens.color.surfaceSecondary : tokens.color.chartGrid;
    parts.push(
      `<line x1="${pt(plotLeft)}" x2="${pt(plotLeft + plotWidth)}" y1="${pt(y)}" y2="${pt(y)}" stroke="${color}" stroke-width="0.5"/>`,
      text(plotLeft - TICK_GAP, y + size * 0.35, tick.label, {
        size,
        anchor: "end",
        color: tokens.color.textSecondary,
      }),
    );
  }

  const count = spec.categories.length;
  const longest = Math.max(0, ...spec.categories.map((category) => textWidth(category, size)));
  const labelTop = plotTop + plotHeight + size + 2;
  let labelsHeight = size + 2;

  if (spec.kind === "line") {
    const pitch = count > 1 ? (plotWidth - 2 * PLOT_INSET) / (count - 1) : 0;
    const xOf = (index: number) =>
      count > 1 ? plotLeft + PLOT_INSET + index * pitch : plotLeft + plotWidth / 2;
    for (const item of spec.series) {
      parts.push(
        `<path d="${linePath(
          item.values,
          (index) => Number(pt(xOf(index))),
          (value) => Number(pt(yOf(value))),
        )}" fill="none" stroke="${item.color}" stroke-width="${LINE_WIDTH}" stroke-linejoin="round" stroke-linecap="round"${dashArray(item.dash, LINE_WIDTH)}/>`,
        ...lonePoints(item.values).map(
          (index) =>
            `<circle cx="${pt(xOf(index))}" cy="${pt(yOf(item.values[index] ?? spec.min))}" r="${POINT_RADIUS}" fill="${item.color}"/>`,
        ),
      );
    }
    // As often as labels fit side by side, kept inside the plot.
    const step = pitch > 0 ? Math.max(1, Math.ceil((longest + 4) / pitch)) : 1;
    for (let index = 0; index < count; index += step) {
      const half = textWidth(spec.categories[index], size) / 2;
      const x = Math.min(Math.max(xOf(index), plotLeft + half), plotLeft + plotWidth - half);
      parts.push(
        text(x, labelTop, spec.categories[index], {
          size,
          anchor: "middle",
          color: tokens.color.textSecondary,
        }),
      );
    }
  } else {
    const band = count > 0 ? plotWidth / count : plotWidth;
    // Every label shows, as on screen: level when they fit side by side, else turned 45° when
    // they sit far enough apart across the slant, else upright, smaller if upright lines touch.
    const angle = longest + 2 <= band ? 0 : band * Math.SQRT1_2 >= size * LABEL_SPACING ? 45 : 90;
    const labelSize = angle === 90 ? Math.min(size, band / LABEL_SPACING) : size;
    const groupWidth = Math.min(band * MAX_BAR_SHARE, spec.series.length * MAX_BAR_WIDTH);
    const barWidth = spec.series.length ? groupWidth / spec.series.length : 0;
    spec.categories.forEach((category, index) => {
      const groupLeft = plotLeft + index * band + (band - groupWidth) / 2;
      spec.series.forEach((item, position) => {
        const value = item.values[index];
        if (value === null) return;
        const y = yOf(value);
        parts.push(
          `<rect x="${pt(groupLeft + position * barWidth)}" y="${pt(y)}" width="${pt(barWidth)}" height="${pt(yOf(spec.min) - y)}" fill="${fills.fill(item.color, item.pattern)}"/>`,
        );
      });
      const middle = plotLeft + (index + 0.5) * band;
      parts.push(
        angle === 0
          ? text(middle, labelTop, category, {
              size,
              anchor: "middle",
              color: tokens.color.textSecondary,
            })
          : // Upright text sits left of its baseline, so the baseline moves right to centre it.
            text(middle + (angle === 90 ? labelSize * 0.35 : 0), labelTop - size / 2, category, {
              size: labelSize,
              anchor: "end",
              color: tokens.color.textSecondary,
              rotate: -angle,
            }),
      );
    });
    if (angle > 0) {
      labelsHeight = ((longest * labelSize) / size) * Math.sin((angle * Math.PI) / 180) + size / 2;
    }
  }
  return { svg: parts.join(""), height: plotTop - top + plotHeight + labelsHeight + 2 };
}

/**
 * The figure as an SVG file: its width in inches, drawn in points, text as text in Arial, the
 * charts stacked one under another and labelled (a), (b)…, with one legend for them all.
 */
export function renderFigureSvg(
  figure: Figure,
  widthInches: FigureWidth,
): { svg: string; widthPoints: number; heightPoints: number } {
  const width = widthInches * POINTS_PER_INCH;
  const sizes = SIZES[widthInches];
  const size = sizes.font;
  const small = size - 1;
  const lineHeight = (fontSize: number) => fontSize * LINE_HEIGHT;
  const textWidthAvailable = width - 2 * MARGIN;
  const parts: string[] = [];
  let y = MARGIN;

  for (const line of wrap(figure.subtitle, textWidthAvailable, size)) {
    parts.push(text(MARGIN, y + size, line, { size, bold: true }));
    y += lineHeight(size);
  }
  y += GAP / 2;
  const fills = new PatternFills();
  const legend = drawLegend(figure, width, size, y, fills);
  parts.push(legend.svg);
  y += legend.height + GAP;

  figure.charts.forEach((spec, index) => {
    const chart = drawChart(spec, panelLetter(index), width, sizes, y, fills);
    parts.push(chart.svg);
    y += chart.height + GAP;
  });

  for (const line of [...figure.notes, ...(figure.details ? [figure.details] : [])].flatMap(
    (paragraph) => wrap(paragraph, textWidthAvailable, small),
  )) {
    parts.push(text(MARGIN, y + small, line, { size: small, color: tokens.color.textSecondary }));
    y += lineHeight(small);
  }
  const height = Math.ceil(y + MARGIN);

  const svg = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${widthInches}in" height="${Number((height / POINTS_PER_INCH).toFixed(4))}in" viewBox="0 0 ${width} ${height}" font-family="${FONT_FAMILY}">`,
    fills.svg(),
    `<rect width="${width}" height="${height}" fill="${tokens.color.surface}"/>`,
    ...parts,
    "</svg>",
  ].join("");
  return { svg, widthPoints: width, heightPoints: height };
}
