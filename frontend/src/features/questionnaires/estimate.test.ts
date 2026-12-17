import { expect, test } from "vitest";

import { estimateCost, estimateRun } from "./estimate";
import { bigFive, dataset } from "./testData";

const withCounts = (authors_kept: number, posts_kept: number) => ({
  ...dataset,
  report: { ...dataset.report, authors_kept, posts_kept },
});

test("counts posts, words and tokens for every author", () => {
  // 10 authors × 3 posts × 25 words; the two items have 7 words together.
  expect(estimateRun(bigFive, withCounts(10, 1000), 3)).toEqual({
    posts: 30,
    words: 750,
    inputTokens: Math.round((750 * 4) / 3 + 10 * (250 + (7 * 4) / 3)),
    outputTokens: 240,
  });
});

test("never counts more posts than the dataset has", () => {
  expect(estimateRun(bigFive, withCounts(10, 12), 20).posts).toBe(12);
});

test("stops at the text that fits in one request per author", () => {
  expect(estimateRun(bigFive, withCounts(1, 1000), 200).words).toBe(2000);
});

test("the cost uses the input and the output price per million tokens", () => {
  const estimate = { posts: 0, words: 0, inputTokens: 2_000_000, outputTokens: 500_000 };
  const model = { model: "a/b", label: "A", input_price: 0.5, output_price: 2 };

  expect(estimateCost(estimate, model)).toBe(2);
});
