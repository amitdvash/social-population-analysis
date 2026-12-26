import { fitsRowsAndCells } from "../../shared/excel";
import type { DownloadLevel, PopulationScores, Resolution, Weighting } from "./api";

export const POLARITY_KEY = "polarity";
const NEUTRAL_KEY = "emotion_neutral";

export type ScoreView = "emotions" | "ekman" | "sentiment";

/** The views of the scores, each with what its scores are, in one line. */
export const SCORE_VIEWS: { value: ScoreView; label: string; description: string }[] = [
  {
    value: "emotions",
    label: "Emotions",
    description:
      "The model's emotions, each 0 to 1: how strongly it reads each one in a post. A post can show several.",
  },
  {
    value: "ekman",
    label: "Ekman groups",
    description:
      "The emotions grouped into Ekman's six basic emotions, and neutral; a group's score in a post is its strongest emotion.",
  },
  {
    value: "sentiment",
    label: "Sentiment",
    description:
      "Negative, neutral and positive; in each post they add up to 1. Polarity is positive minus negative.",
  },
];

/** How a population's score weighs its posts, each with what that means, in one line. */
export const WEIGHTINGS: { value: Weighting; label: string; description: string }[] = [
  {
    value: "author",
    label: "Each author counts once",
    description: "A population's score is the mean of its authors' means; each author counts once.",
  },
  {
    value: "post",
    label: "Each post counts once",
    description:
      "A population's score is the mean of its posts; authors with more posts weigh more.",
  },
];

/** "Each author counts once" or "Each post counts once". */
export const weightingLabel = (weighting: Weighting) =>
  WEIGHTINGS.find((option) => option.value === weighting)?.label ?? weighting;

/** How many emotions show before the researcher chooses. */
const DEFAULT_EMOTION_COUNT = 8;

/** "emotion_nervousness" -> "Nervousness"; "ekman_joy" -> "Joy"; "polarity" -> "Polarity". */
export function scoreLabel(key: string): string {
  const name = key.slice(key.indexOf("_") + 1);
  return name.charAt(0).toUpperCase() + name.slice(1);
}

/** Every score the API gives, so a new model or score column shows without a change here. */
export function scoreKeys(populations: PopulationScores[]): string[] {
  return [...new Set(populations.flatMap((population) => Object.keys(population.scores)))];
}

const keysStartingWith = (prefix: string, populations: PopulationScores[]) =>
  scoreKeys(populations).filter((key) => key.startsWith(prefix));

/** The emotions the researcher can choose from, A to Z; `emotion_neutral` is shown with Ekman. */
export function emotionKeys(populations: PopulationScores[]): string[] {
  return keysStartingWith("emotion_", populations)
    .filter((key) => key !== NEUTRAL_KEY)
    .sort();
}

function highestMean(key: string, populations: PopulationScores[]): number {
  return Math.max(...populations.map((population) => population.scores[key] ?? 0));
}

/** The emotions, the one a population scores highest on first. */
export function sortByHighestMean(keys: string[], populations: PopulationScores[]): string[] {
  return [...keys].sort(
    (first, second) => highestMean(second, populations) - highestMean(first, populations),
  );
}

/** The emotions with the highest mean in any population, before the researcher chooses. */
export function defaultEmotions(populations: PopulationScores[]): string[] {
  return sortByHighestMean(emotionKeys(populations), populations).slice(0, DEFAULT_EMOTION_COUNT);
}

/** The scores the chart draws, one bar for each. */
export function chartKeys(
  view: ScoreView,
  chosenEmotions: string[],
  populations: PopulationScores[],
): string[] {
  if (view === "emotions") return sortByHighestMean(chosenEmotions, populations);
  if (view === "sentiment") return keysStartingWith("sentiment_", populations);
  const keys = scoreKeys(populations);
  return [
    ...keys.filter((key) => key.startsWith("ekman_")),
    ...keys.filter((key) => key === NEUTRAL_KEY),
  ];
}

/** The scores the table shows: the chart's, and polarity (-1 to 1) next to sentiment. */
export function tableKeys(
  view: ScoreView,
  chosenEmotions: string[],
  populations: PopulationScores[],
): string[] {
  const keys = chartKeys(view, chosenEmotions, populations);
  return view === "sentiment" && scoreKeys(populations).includes(POLARITY_KEY)
    ? [...keys, POLARITY_KEY]
    : keys;
}

// A file's columns are its identifying columns and its scores, as the backend's PostScores,
// AuthorScores and PopulationScores give them: post_id, author_id and population; author_id,
// population and post_count; population and author_count. A post's file has the emotion and
// sentiment scores only, not the Ekman groups or polarity the API derives on read.
const IDENTIFYING_COLUMNS: Record<DownloadLevel, number> = {
  posts: 3,
  authors: 3,
  populations: 2,
};

function columnsOf(level: DownloadLevel, keys: string[]): number {
  const scores =
    level === "posts"
      ? keys.filter((key) => key.startsWith("emotion_") || key.startsWith("sentiment_"))
      : keys;
  return IDENTIFYING_COLUMNS[level] + scores.length;
}

/** Whether the backend can write `rows` rows of this download as an Excel file. */
export function fitsInExcel(level: DownloadLevel, rows: number, keys: string[]): boolean {
  return fitsRowsAndCells(rows, columnsOf(level, keys));
}

// The over-time file's columns before its scores: period_start, population, post_count and
// author_count, as the backend's PopulationPeriodScores.
const OVER_TIME_IDENTIFYING_COLUMNS = 4;

/** Whether the backend can write `rows` rows of scores over time as an Excel file. */
export function overTimeFitsInExcel(rows: number, keys: string[]): boolean {
  return fitsRowsAndCells(rows, OVER_TIME_IDENTIFYING_COLUMNS + keys.length);
}

/** The first day of the period that holds `date`, both YYYY-MM-DD in UTC; weeks start on Monday. */
export function periodStartOf(date: string, resolution: Resolution): string {
  if (resolution === "month") return `${date.slice(0, 7)}-01`;
  if (resolution === "year") return `${date.slice(0, 4)}-01-01`;
  if (resolution === "day") return date;
  const day = new Date(date);
  // getUTCDay() counts from Sunday (0); a Monday-first week goes back (day + 6) % 7 days.
  day.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7));
  return day.toISOString().slice(0, 10);
}

/** The first day of the period after the one that starts on `start`, both YYYY-MM-DD in UTC. */
export function nextPeriodStart(start: string, resolution: Resolution): string {
  const date = new Date(start);
  if (resolution === "day") date.setUTCDate(date.getUTCDate() + 1);
  if (resolution === "week") date.setUTCDate(date.getUTCDate() + 7);
  if (resolution === "month") date.setUTCMonth(date.getUTCMonth() + 1);
  if (resolution === "year") date.setUTCFullYear(date.getUTCFullYear() + 1);
  return date.toISOString().slice(0, 10);
}

/**
 * Every period from the one starting on `first` to the one starting on `last`, so a chart
 * leaves a gap for a period the API left out because nobody posted in it. The API's periods
 * start on a Monday, a 1st or a 1 January, so each next one is a whole step on.
 */
export function periodsBetween(first: string, last: string, resolution: Resolution): string[] {
  const periods: string[] = [];
  for (let start = first; start <= last; start = nextPeriodStart(start, resolution)) {
    periods.push(start);
  }
  return periods;
}

const DAY_MS = 24 * 60 * 60 * 1000;

/** How many periods `periodsBetween` gives, counted without listing them. */
export function periodCount(first: string, last: string, resolution: Resolution): number {
  const years = Number(last.slice(0, 4)) - Number(first.slice(0, 4));
  if (resolution === "year") return years + 1;
  if (resolution === "month") {
    return years * 12 + Number(last.slice(5, 7)) - Number(first.slice(5, 7)) + 1;
  }
  const days = Math.round((Date.parse(last) - Date.parse(first)) / DAY_MS);
  return Math.floor(days / (resolution === "week" ? 7 : 1)) + 1;
}

// The over-time charts share one axis from 0, rounded up in these steps.
const FINE_SCALE_STEP = 0.02;
const SCALE_STEP = 0.1;

/**
 * The top of the over-time charts' shared axis: the next step above the highest score, at
 * most 1. Steps of 0.02 under 0.1, so low scores don't lie flat, and 0.1 above; either way
 * the middle tick has two decimals.
 */
export function scaleTop(highest: number): number {
  const step = highest < SCALE_STEP ? FINE_SCALE_STEP : SCALE_STEP;
  // Rounded first, so 0.30000000000000004 is 0.3 and not a step more.
  const steps = Math.max(1, Math.ceil(Number((highest / step).toFixed(6))));
  return Math.min(1, Number((steps * step).toFixed(2)));
}
