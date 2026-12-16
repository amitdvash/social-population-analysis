import { expect, test } from "vitest";

import type { PopulationScores } from "./api";
import {
  chartKeys,
  defaultEmotions,
  emotionKeys,
  fitsInExcel,
  scoreKeys,
  scoreLabel,
  sortByHighestMean,
  tableKeys,
} from "./scores";

const EMOTIONS = [
  ...["admiration", "amusement", "anger", "annoyance", "approval", "caring", "confusion"],
  ...["curiosity", "desire", "disappointment", "disapproval", "disgust", "embarrassment"],
  ...["excitement", "fear", "gratitude", "grief", "joy", "love", "nervousness", "optimism"],
  ...["pride", "realization", "relief", "remorse", "sadness", "surprise"],
];
const EKMAN = ["anger", "disgust", "fear", "joy", "sadness", "surprise"];
// The 38 scores the API gives, as the backend's SCORE_COLUMNS.
const ALL_KEYS = [
  ...EMOTIONS.map((label) => `emotion_${label}`),
  ...EKMAN.map((group) => `ekman_${group}`),
  "emotion_neutral",
  "sentiment_negative",
  "sentiment_neutral",
  "sentiment_positive",
  "polarity",
];

const population = (name: string, scores: Record<string, number>): PopulationScores => ({
  population: name,
  author_count: 10,
  scores,
});
const full = [population("Doctors", Object.fromEntries(ALL_KEYS.map((key) => [key, 0.1])))];
const doctors = population("Doctors", { emotion_fear: 0.2, emotion_joy: 0.1, emotion_love: 0.3 });
const nurses = population("Nurses", { emotion_fear: 0.4, emotion_joy: 0.05 });

test("the emotions to choose from are the emotion scores the API gives, without neutral, A to Z", () => {
  const keys = emotionKeys(full);

  expect(keys).toHaveLength(27);
  expect(keys).not.toContain("emotion_neutral");
  expect(keys).toEqual([...keys].sort());
});

test("a score the API adds shows up without a change here", () => {
  const withNewEmotion = [population("Doctors", { emotion_awe: 0.2, emotion_fear: 0.1 })];

  expect(emotionKeys(withNewEmotion)).toEqual(["emotion_awe", "emotion_fear"]);
  expect(scoreKeys(withNewEmotion)).toEqual(["emotion_awe", "emotion_fear"]);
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
  const rising = Object.fromEntries(
    EMOTIONS.map((label, index) => [`emotion_${label}`, index / 100]),
  );

  const chosen = defaultEmotions([population("Doctors", rising)]);

  expect(chosen).toEqual(
    EMOTIONS.slice(-8)
      .reverse()
      .map((label) => `emotion_${label}`),
  );
});

test("the emotions view charts the chosen emotions and nothing else", () => {
  const keys = chartKeys("emotions", ["emotion_joy", "emotion_fear"], [doctors, nurses]);

  expect(keys).toEqual(["emotion_fear", "emotion_joy"]);
});

test("the Ekman view charts the six groups and neutral", () => {
  expect(chartKeys("ekman", [], full)).toEqual([
    ...EKMAN.map((group) => `ekman_${group}`),
    "emotion_neutral",
  ]);
});

test("polarity is in the sentiment table, not its chart, since it ranges from -1 to 1", () => {
  const sentiment = ["sentiment_negative", "sentiment_neutral", "sentiment_positive"];

  expect(chartKeys("sentiment", [], full)).toEqual(sentiment);
  expect(tableKeys("sentiment", [], full)).toEqual([...sentiment, "polarity"]);
  expect(tableKeys("ekman", [], full)).not.toContain("polarity");
});

test("a population file always fits in Excel", () => {
  expect(fitsInExcel("populations", 5, ALL_KEYS)).toBe(true);
});

test("an author file fits in Excel up to 48,780 authors, at 41 columns", () => {
  expect(fitsInExcel("authors", 48_780, ALL_KEYS)).toBe(true);
  expect(fitsInExcel("authors", 48_781, ALL_KEYS)).toBe(false);
});

test("a post file fits in Excel up to 58,823 posts, at 34 columns", () => {
  expect(fitsInExcel("posts", 58_823, ALL_KEYS)).toBe(true);
  expect(fitsInExcel("posts", 58_824, ALL_KEYS)).toBe(false);
});

test("a file with no rows fits in Excel", () => {
  expect(fitsInExcel("posts", 0, ALL_KEYS)).toBe(true);
});

test("a score column added by the API makes the files wider", () => {
  expect(fitsInExcel("authors", 48_780, [...ALL_KEYS, "emotion_awe"])).toBe(false);
});
