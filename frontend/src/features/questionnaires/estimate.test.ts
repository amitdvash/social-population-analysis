import { expect, test } from "vitest";

import { countAuthorsToScore, estimateRun } from "./estimate";
import { bigFive, everyPost } from "./testData";

const matching = (authors: number, posts: number) => ({ authors, posts, populations: [] });

test("counts posts, words and tokens for every author", () => {
  // 10 authors × 3 posts × 25 words; the two items have 7 words together.
  expect(estimateRun(bigFive, 3, matching(10, 1000), undefined)).toEqual({
    posts: 30,
    words: 750,
    inputTokens: Math.round((750 * 4) / 3 + 10 * (250 + (7 * 4) / 3)),
    outputTokens: 240,
  });
});

test("never counts more posts than match the scope", () => {
  expect(estimateRun(bigFive, 20, matching(10, 12), undefined).posts).toBe(12);
});

test("a population with many posts does not make up for one with few", () => {
  const uneven = {
    authors: 27690,
    posts: 1817690,
    populations: [
      { population: "Doctors", authors: 10000, posts: 1800000 },
      { population: "Nurses", authors: 17690, posts: 17690 },
    ],
  };
  const chosen = [
    { population: "Doctors", authors: 20 },
    { population: "Nurses", authors: null },
  ];
  // 20 doctors × 20 posts, and the one post each nurse has.
  expect(estimateRun(bigFive, 20, uneven, chosen).posts).toBe(18090);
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
