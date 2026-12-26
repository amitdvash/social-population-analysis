import { expect, test } from "vitest";

import { tokens } from "../../../design-system/theme";
import { chartTicks, type ChartSpec, type Figure } from "./chartSpec";
import { panelLetter, renderFigureSvg } from "./figureSvg";

const DOCTORS = tokens.color.accent;
const NURSES = tokens.color.heading;

const line = (key: string, values: (number | null)[][]): ChartSpec => ({
  kind: "line",
  key,
  title: key,
  categories: ["Jan", "Feb", "Mar", "Apr", "May"],
  categoryTitles: ["Jan 2026", "Feb 2026", "Mar 2026", "Apr 2026", "May 2026 · partial"],
  series: values.map((points, index) => ({
    label: ["Doctors", "Nurses"][index],
    color: [DOCTORS, NURSES][index],
    values: points,
  })),
  min: 0,
  max: 0.4,
});

const figure = (overrides: Partial<Figure> = {}): Figure => ({
  charts: [
    // A gap in March, so Doctors is two pieces.
    line("Joy", [
      [0.4, 0.2, null, 0.1, 0],
      [0.1, 0.1, 0.1, 0.1, 0.3],
    ]),
    line("Fear", [[0.1, null, 0.2, null, 0.3]]),
    line("Anger", [[0.2, 0.2, 0.2, 0.2, 0.2]]),
  ],
  legend: [
    { label: "Doctors", color: DOCTORS },
    { label: "Nurses", color: NURSES },
  ],
  subtitle: "Each author counts once: a population's score is the mean of its authors' means.",
  notes: ["A gap means no posts in that period."],
  details: null,
  ...overrides,
});

function parse(svg: string): SVGSVGElement {
  return new DOMParser().parseFromString(svg, "image/svg+xml")
    .documentElement as unknown as SVGSVGElement;
}

const texts = (svg: SVGSVGElement) =>
  Array.from(svg.querySelectorAll("text"), (text) => text.textContent);

test("the figure is as wide as a column, in inches, drawn in points, with its text as text", () => {
  const { svg, widthPoints, heightPoints } = renderFigureSvg(figure(), 3.5);
  const root = parse(svg);

  expect(widthPoints).toBe(252);
  expect(root.getAttribute("width")).toBe("3.5in");
  expect(Number.parseFloat(root.getAttribute("height") ?? "")).toBeCloseTo(heightPoints / 72, 4);
  expect(root.getAttribute("viewBox")).toBe(`0 0 252 ${heightPoints}`);
  expect(root.getAttribute("font-family")).toBe("Arial, Helvetica, sans-serif");
  expect(root.querySelectorAll("image")).toHaveLength(0);
  expect(renderFigureSvg(figure(), 7).widthPoints).toBe(504);
});

test("the charts are stacked and labelled (a), (b), (c), under one legend", () => {
  const root = parse(renderFigureSvg(figure(), 3.5).svg);

  const titles = texts(root).filter((text) => /^\([a-z]+\)/.test(text ?? ""));
  expect(titles).toEqual(["(a) Joy", "(b) Fear", "(c) Anger"]);
  const tops = Array.from(root.querySelectorAll("text[font-weight=bold]"), (text) =>
    Number(text.getAttribute("y")),
  );
  expect(tops).toEqual([...tops].sort((first, second) => first - second));
  expect(texts(root).filter((text) => text === "Doctors")).toHaveLength(1);
  expect(texts(root)).toContain("A gap means no posts in that period.");
});

test("each chart's ticks are the screen's, and its values sit on them", () => {
  const spec = figure().charts[0];
  const root = parse(renderFigureSvg(figure({ charts: [spec] }), 3.5).svg);

  const labels = chartTicks(spec).map((tick) => tick.label);
  expect(labels).toEqual(["0.40", "0.20", "0.00"]);
  for (const label of labels) expect(texts(root)).toContain(label);
  const gridY = Array.from(root.querySelectorAll("line[stroke-width='0.5']"), (grid) =>
    Number(grid.getAttribute("y1")),
  );
  // Doctors starts at 0.4, the top tick, and ends at 0, the bottom one.
  const doctors = root.querySelector(`path[stroke='${DOCTORS}']`)?.getAttribute("d") ?? "";
  const ys = Array.from(doctors.matchAll(/[ML][\d.]+ ([\d.]+)/g), (match) => Number(match[1]));
  expect(ys[0]).toBeCloseTo(gridY[0], 1);
  expect(ys[ys.length - 1]).toBeCloseTo(gridY[2], 1);
});

test("a gap breaks the line, and a point alone is a dot", () => {
  const root = parse(renderFigureSvg(figure({ charts: [figure().charts[1]] }), 3.5).svg);

  const path = root.querySelector("path")?.getAttribute("d") ?? "";
  // Fear has points in January, March and May with gaps between: three dots, no line.
  expect(path).not.toContain("L");
  expect(root.querySelectorAll("circle")).toHaveLength(3);
  const joy = parse(renderFigureSvg(figure({ charts: [figure().charts[0]] }), 3.5).svg);
  const doctors = joy.querySelector(`path[stroke='${DOCTORS}']`)?.getAttribute("d") ?? "";
  expect(doctors.match(/M/g)).toHaveLength(2);
  expect(joy.querySelectorAll("circle")).toHaveLength(0);
});

test("the subtitle and notes are always drawn; the run's details only when asked", () => {
  const plain = texts(parse(renderFigureSvg(figure(), 3.5).svg)).join(" ");
  const detailed = texts(
    parse(
      renderFigureSvg(figure({ details: "Run #12 · Lab · Emotions · Aggregation version 3." }), 7)
        .svg,
    ),
  ).join(" ");

  for (const text of [plain, detailed]) {
    expect(text).toMatch(/Each author counts once: a population's score/);
    expect(text).toContain("A gap means no posts in that period.");
  }
  expect(plain).not.toMatch(/Run #12/);
  expect(detailed).toMatch(/Run #12 · Lab · Emotions · Aggregation version 3/);
});

test("bars draw each value and leave out a missing one, every label shown", () => {
  const bars: ChartSpec = {
    kind: "bar",
    key: "overall",
    title: "Emotions",
    categories: ["Admiration", "Amusement", "Disappointment", "Nervousness"],
    categoryTitles: ["Admiration", "Amusement", "Disappointment", "Nervousness"],
    series: [
      { label: "Doctors", color: DOCTORS, values: [0.2, null, 0.3, 0.1] },
      { label: "Nurses", color: NURSES, values: [0.4, 0.1, 0.2, 0.1] },
    ],
    min: 0,
    max: 0.4,
  };
  const root = parse(renderFigureSvg(figure({ charts: [bars] }), 3.5).svg);

  // The background, the two legend swatches and seven bars.
  expect(root.querySelectorAll("rect")).toHaveLength(1 + 2 + 7);
  for (const label of ["0.4", "0.2", "0", ...bars.categories]) {
    expect(texts(root)).toContain(label);
  }
});

test("27 emotions in a single column stand upright, each label a font size from the next", () => {
  const emotions = Array.from({ length: 27 }, (_, index) => `Emotion ${index + 1}`);
  const bars: ChartSpec = {
    kind: "bar",
    key: "overall",
    title: "Emotions",
    categories: emotions,
    categoryTitles: emotions,
    series: [{ label: "Doctors", color: DOCTORS, values: emotions.map(() => 0.2) }],
    min: 0,
    max: 0.4,
  };
  const { svg, heightPoints } = renderFigureSvg(figure({ charts: [bars] }), 3.5);

  const labels = Array.from(parse(svg).querySelectorAll("text")).filter((text) =>
    emotions.includes(text.textContent ?? ""),
  );
  expect(labels.map((label) => label.textContent)).toEqual(emotions);
  expect(labels.every((label) => label.getAttribute("transform")?.startsWith("rotate(-90 "))).toBe(
    true,
  );
  const xs = labels.map((label) => Number(label.getAttribute("x")));
  const size = Number(labels[0].getAttribute("font-size"));
  for (let index = 1; index < xs.length; index++) {
    expect(xs[index] - xs[index - 1]).toBeGreaterThanOrEqual(size);
  }
  // The figure is tall enough for the longest label standing upright under the plot.
  const bottom = Math.max(...labels.map((label) => Number(label.getAttribute("y"))));
  expect(heightPoints).toBeGreaterThan(bottom + "Emotion 27".length * size * 0.56);
});

test("text is escaped", () => {
  const svg = renderFigureSvg(
    figure({ legend: [{ label: "A & <B>", color: tokens.color.text }] }),
    3.5,
  ).svg;

  expect(svg).toContain("A &amp; &lt;B&gt;");
  expect(texts(parse(svg))).toContain("A & <B>");
});

test("27 charts each have their own letter", () => {
  expect([0, 1, 25, 26, 27].map(panelLetter)).toEqual(["a", "b", "z", "aa", "ab"]);
});

test("lines keep their dash and bars their pattern, in the charts and in the legend", () => {
  const dashed = figure({
    charts: [
      {
        ...line("Joy", [
          [0.1, 0.2, 0.3, 0.2, 0.1],
          [0.2, 0.2, 0.2, 0.2, 0.2],
        ]),
        series: [
          { label: "Doctors", color: DOCTORS, dash: "solid", values: [0.1, 0.2, 0.3, 0.2, 0.1] },
          { label: "Nurses", color: NURSES, dash: "dashed", values: [0.2, 0.2, 0.2, 0.2, 0.2] },
        ],
      },
    ],
    legend: [
      { label: "Doctors", color: DOCTORS, dash: "solid" },
      { label: "Nurses", color: NURSES, dash: "dashed" },
    ],
  });
  const lines = parse(renderFigureSvg(dashed, 3.5).svg);
  // The Nurses line and its legend swatch; Doctors' are solid.
  expect(lines.querySelectorAll("[stroke-dasharray]")).toHaveLength(2);

  const patterned = figure({
    charts: [
      {
        kind: "bar",
        key: "overall",
        title: "Emotions",
        categories: ["Joy"],
        categoryTitles: ["Joy"],
        series: [
          { label: "Doctors", color: DOCTORS, pattern: "solid", values: [0.2] },
          { label: "Nurses", color: NURSES, pattern: "stripes", values: [0.3] },
        ],
        min: 0,
        max: 0.4,
      },
    ],
    legend: [
      { label: "Doctors", color: DOCTORS, pattern: "solid" },
      { label: "Nurses", color: NURSES, pattern: "stripes" },
    ],
  });
  const bars = parse(renderFigureSvg(patterned, 3.5).svg);
  const id = bars.querySelector("pattern")?.getAttribute("id");
  expect(bars.querySelectorAll("pattern")).toHaveLength(1);
  // The Nurses bar and its swatch use the stripes; Doctors' are plain.
  expect(bars.querySelectorAll(`[fill="url(#${id})"]`)).toHaveLength(2);
  expect(bars.querySelectorAll(`rect[fill="${DOCTORS}"]`)).toHaveLength(2);
});
