import { expect, test } from "vitest";

import { estimateRun } from "./estimate";
import { bigFive, dataset } from "./testData";

const withCounts = (authors_kept: number, posts_kept: number) => ({
  ...dataset,
  report: { ...dataset.report, authors_kept, posts_kept },
});

test("counts posts, words and tokens for every author", () => {
  // 10 authors × 3 posts × 25 words; the two items have 7 words together.
  expect(estimateRun(bigFive, withCounts(10, 1000), 3, 10)).toEqual({
    posts: 30,
    words: 750,
    inputTokens: Math.round((750 * 4) / 3 + 10 * (250 + (7 * 4) / 3)),
    outputTokens: 240,
  });
});

test("counts only the authors the run scores", () => {
  expect(estimateRun(bigFive, withCounts(10, 1000), 3, 4).posts).toBe(12);
});

test("never counts more posts than the dataset has", () => {
  expect(estimateRun(bigFive, withCounts(10, 12), 20, 10).posts).toBe(12);
});
