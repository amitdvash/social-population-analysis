import { expect, test } from "vitest";

import { detailsLine, periodsNote, weightingSubtitle } from "./figureText";

test("both weightings are named on a figure", () => {
  expect(weightingSubtitle("author")).toMatch(/^Each author counts once:/);
  expect(weightingSubtitle("post")).toMatch(/^Each post counts once:/);
});

test("only weekly periods say the day weeks start on", () => {
  expect(periodsNote("day")).toBe("Daily periods, UTC.");
  expect(periodsNote("week")).toBe("Weekly periods, UTC, weeks from Monday.");
  expect(periodsNote("month")).toBe("Monthly periods, UTC.");
  expect(periodsNote("year")).toBe("Yearly periods, UTC.");
});

test("the details are the run, its view and the aggregation version", () => {
  expect(detailsLine({ run: "Run #12 · lab", view: "Emotions", aggregationVersion: "3" })).toBe(
    "Run #12 · lab · Emotions · Aggregation version 3.",
  );
});
