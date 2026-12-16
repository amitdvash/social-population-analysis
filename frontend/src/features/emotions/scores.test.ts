import { expect, test } from "vitest";

import type { PopulationScores } from "./api";
import {
  EMOTION_KEYS,
  chartKeys,
  defaultEmotions,
  fitsInExcel,
  scoreLabel,
  sortByHighestMean,
  tableKeys,
} from "./scores";

const population = (name: string, scores: Record<string, number>): PopulationScores => ({
  population: name,
  author_count: 10,
  scores,
});
const doctors = population("Doctors", { emotion_fear: 0.2, emotion_joy: 0.1, emotion_love: 0.3 });
const nurses = population("Nurses", { emotion_fear: 0.4, emotion_joy: 0.05 });

test("there are 27 emotions to choose from, without neutral", () => {
  expect(EMOTION_KEYS).toHaveLength(27);
  expect(EMOTION_KEYS).not.toContain("emotion_neutral");
});

test("a score reads as its name", () => {
  expect(scoreLabel("emotion_nervousness")).toBe("Nervousness");
  expect(scoreLabel("ekman_anger")).toBe("Anger");
  expect(scoreLabel("sentiment_positive")).toBe("Positive");
  expect(scoreLabel("polarity")).toBe("Polarity");
});

test("emotions sort by the highest mean in any population", () => {
  expect(
    sortByHighestMean(["emotion_joy", "emotion_fear", "emotion_love"], [doctors, nurses]),
  ).toEqual(["emotion_fear", "emotion_love", "emotion_joy"]);
});

test("the default emotions are the 8 with the highest mean in any population", () => {
  const scores = Object.fromEntries(EMOTION_KEYS.map((key, index) => [key, index / 100]));

  const chosen = defaultEmotions([population("Doctors", scores)]);

  expect(chosen).toEqual(EMOTION_KEYS.slice(-8).reverse());
});

test("the emotions view charts the chosen emotions and nothing else", () => {
  const keys = chartKeys("emotions", ["emotion_joy", "emotion_fear"], [doctors, nurses]);

  expect(keys).toEqual(["emotion_fear", "emotion_joy"]);
});

test("the Ekman view charts the six groups and neutral", () => {
  expect(chartKeys("ekman", [], [])).toEqual([
    "ekman_anger",
    "ekman_disgust",
    "ekman_fear",
    "ekman_joy",
    "ekman_sadness",
    "ekman_surprise",
    "emotion_neutral",
  ]);
});

test("polarity is in the sentiment table, not its chart, since it ranges from -1 to 1", () => {
  expect(chartKeys("sentiment", [], [])).toEqual([
    "sentiment_negative",
    "sentiment_neutral",
    "sentiment_positive",
  ]);
  expect(tableKeys("sentiment", [], [])).toEqual([
    "sentiment_negative",
    "sentiment_neutral",
    "sentiment_positive",
    "polarity",
  ]);
  expect(tableKeys("ekman", [], [])).not.toContain("polarity");
});

test("a population file always fits in Excel", () => {
  expect(fitsInExcel("populations", 5)).toBe(true);
});

test("an author file fits in Excel up to 48,780 authors, at 41 columns", () => {
  expect(fitsInExcel("authors", 48_780)).toBe(true);
  expect(fitsInExcel("authors", 48_781)).toBe(false);
});

test("a post file fits in Excel up to 58,823 posts, at 34 columns", () => {
  expect(fitsInExcel("posts", 58_823)).toBe(true);
  expect(fitsInExcel("posts", 58_824)).toBe(false);
});

test("a file with no rows fits in Excel", () => {
  expect(fitsInExcel("posts", 0)).toBe(true);
});
