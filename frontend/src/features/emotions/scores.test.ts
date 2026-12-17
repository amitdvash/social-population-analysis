import { expect, test } from "vitest";

import type { PopulationScores, Resolution } from "./api";
import {
  chartKeys,
  defaultEmotions,
  emotionKeys,
  fitsInExcel,
  nextPeriodStart,
  overTimeFitsInExcel,
  periodCount,
  periodStartOf,
  periodsBetween,
  scaleTop,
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

test("a file of scores over time fits in Excel up to 47,619 rows, at 42 columns", () => {
  expect(overTimeFitsInExcel(47_619, ALL_KEYS)).toBe(true);
  expect(overTimeFitsInExcel(47_620, ALL_KEYS)).toBe(false);
});

test("every day between two days, both included, across a month's end", () => {
  expect(periodsBetween("2026-11-29", "2026-12-02", "day")).toEqual([
    "2026-11-29",
    "2026-11-30",
    "2026-12-01",
    "2026-12-02",
  ]);
});

test("weeks step from Monday to Monday, across a year's end", () => {
  expect(periodsBetween("2026-12-21", "2027-01-04", "week")).toEqual([
    "2026-12-21",
    "2026-12-28",
    "2027-01-04",
  ]);
  expect(new Date("2027-01-04").getUTCDay()).toBe(1);
});

test("months step from 1st to 1st, whatever their length, and years from 1 January", () => {
  expect(periodsBetween("2026-11-01", "2027-02-01", "month")).toEqual([
    "2026-11-01",
    "2026-12-01",
    "2027-01-01",
    "2027-02-01",
  ]);
  expect(periodsBetween("2024-01-01", "2026-01-01", "year")).toEqual([
    "2024-01-01",
    "2025-01-01",
    "2026-01-01",
  ]);
});

test("one period is a list of one", () => {
  expect(periodsBetween("2026-12-07", "2026-12-07", "week")).toEqual(["2026-12-07"]);
});

test("periods are counted as periodsBetween lists them, at every resolution", () => {
  const ranges: [string, string, Resolution][] = [
    ["2026-11-29", "2026-12-02", "day"],
    ["2026-12-21", "2027-01-04", "week"],
    ["2026-11-01", "2027-02-01", "month"],
    ["2024-01-01", "2026-01-01", "year"],
    ["2026-12-07", "2026-12-07", "week"],
  ];
  for (const [first, last, resolution] of ranges) {
    expect(periodCount(first, last, resolution)).toBe(
      periodsBetween(first, last, resolution).length,
    );
  }
});

test("periods from a year read while it is typed are counted, not listed", () => {
  expect(periodCount("0002-01-01", "2026-12-17", "day")).toBe(739_602);
  expect(periodCount("0001-12-31", "2026-12-14", "week")).toBe(105_658);
  expect(periodCount("0002-01-01", "2026-12-01", "month")).toBe(24_300);
});

test("the next period of February starts on 1 March, in UTC", () => {
  expect(nextPeriodStart("2026-02-01", "month")).toBe("2026-03-01");
  expect(nextPeriodStart("2024-02-28", "day")).toBe("2024-02-29");
});

test("the shared scale rounds up to the next 0.1, or 0.02 under 0.1, and stops at 1", () => {
  expect(scaleTop(0.21)).toBe(0.3);
  expect(scaleTop(0.1 + 0.2)).toBe(0.3);
  expect(scaleTop(0.05)).toBe(0.06);
  expect(scaleTop(0.97)).toBe(1);
  expect(scaleTop(0)).toBe(0.02);
});

test("the period that holds a date starts on that day, its Monday, its 1st or its 1 January", () => {
  expect(periodStartOf("2026-12-09", "day")).toBe("2026-12-09");
  expect(periodStartOf("2026-12-09", "week")).toBe("2026-12-07");
  expect(periodStartOf("2026-12-07", "week")).toBe("2026-12-07");
  expect(periodStartOf("2027-01-03", "week")).toBe("2026-12-28");
  expect(periodStartOf("2026-12-09", "month")).toBe("2026-12-01");
  expect(periodStartOf("2026-12-09", "year")).toBe("2026-01-01");
});
