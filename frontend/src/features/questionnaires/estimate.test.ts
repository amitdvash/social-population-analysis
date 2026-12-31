import { expect, test } from "vitest";

import { countAuthorsToScore, estimateRun } from "./estimate";
import { bigFive, everyPost } from "./testData";

test("counts posts, words and tokens for every author", () => {
  // 10 authors × 3 posts × 25 words; the two items have 7 words together.
  expect(estimateRun(bigFive, 3, 10, 1000)).toEqual({
    posts: 30,
    words: 750,
    inputTokens: Math.round((750 * 4) / 3 + 10 * (250 + (7 * 4) / 3)),
    outputTokens: 240,
  });
});

test("counts only the authors the run scores", () => {
  expect(estimateRun(bigFive, 3, 4, 1000).posts).toBe(12);
});

test("never counts more posts than match the scope", () => {
  expect(estimateRun(bigFive, 20, 10, 12).posts).toBe(12);
});

test("scores every matching author, or each chosen population's sample", () => {
  expect(countAuthorsToScore(everyPost, undefined)).toBe(4120);
  expect(
    countAuthorsToScore(everyPost, [
      { population: "Doctors", authors: 20 },
      { population: "Nurses", authors: null },
    ]),
  ).toBe(1830);
  expect(countAuthorsToScore(everyPost, [{ population: "Doctors", authors: 20 }])).toBe(20);
});
