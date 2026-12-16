import type { DownloadLevel, PopulationScores } from "./api";

const EMOTION_LABELS = [
  "admiration",
  "amusement",
  "anger",
  "annoyance",
  "approval",
  "caring",
  "confusion",
  "curiosity",
  "desire",
  "disappointment",
  "disapproval",
  "disgust",
  "embarrassment",
  "excitement",
  "fear",
  "gratitude",
  "grief",
  "joy",
  "love",
  "nervousness",
  "optimism",
  "pride",
  "realization",
  "relief",
  "remorse",
  "sadness",
  "surprise",
] as const;

/** The 27 emotions the researcher can choose from; `emotion_neutral` is shown with Ekman. */
export const EMOTION_KEYS: string[] = EMOTION_LABELS.map((label) => `emotion_${label}`);

const EKMAN_KEYS = ["anger", "disgust", "fear", "joy", "sadness", "surprise"].map(
  (group) => `ekman_${group}`,
);
const SENTIMENT_KEYS = ["negative", "neutral", "positive"].map((label) => `sentiment_${label}`);
export const POLARITY_KEY = "polarity";

export type ScoreView = "emotions" | "ekman" | "sentiment";

export const SCORE_VIEWS: { value: ScoreView; label: string }[] = [
  { value: "emotions", label: "Emotions" },
  { value: "ekman", label: "Ekman groups" },
  { value: "sentiment", label: "Sentiment" },
];

/** How many emotions show before the researcher chooses. */
const DEFAULT_EMOTION_COUNT = 8;

/** "emotion_nervousness" -> "Nervousness"; "ekman_joy" -> "Joy"; "polarity" -> "Polarity". */
export function scoreLabel(key: string): string {
  const name = key.slice(key.indexOf("_") + 1);
  return name.charAt(0).toUpperCase() + name.slice(1);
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
  return sortByHighestMean(EMOTION_KEYS, populations).slice(0, DEFAULT_EMOTION_COUNT);
}

/** The scores the chart draws, as bars from 0 to 1. */
export function chartKeys(
  view: ScoreView,
  chosenEmotions: string[],
  populations: PopulationScores[],
): string[] {
  if (view === "emotions") return sortByHighestMean(chosenEmotions, populations);
  if (view === "ekman") return [...EKMAN_KEYS, "emotion_neutral"];
  return SENTIMENT_KEYS;
}

/** The scores the table shows: the chart's, and polarity (-1 to 1) next to sentiment. */
export function tableKeys(
  view: ScoreView,
  chosenEmotions: string[],
  populations: PopulationScores[],
): string[] {
  const keys = chartKeys(view, chosenEmotions, populations);
  return view === "sentiment" ? [...keys, POLARITY_KEY] : keys;
}

// backend/src/shared/export.py: an Excel file holds up to MAX_XLSX_CELLS cells (rows x
// columns) and, with its header row, MAX_XLSX_ROWS rows.
export const MAX_XLSX_CELLS = 2_000_000;
const MAX_XLSX_ROWS = 1_048_576;

// Columns of each download: the 38 score columns (emotions/constants.py SCORE_COLUMNS) and
// the identifying columns of PostScores, AuthorScores and PopulationScores. A post's file
// has the 33 columns of the result schema plus its author's population.
const XLSX_COLUMNS: Record<DownloadLevel, number> = { posts: 34, authors: 41, populations: 40 };

/** Whether the backend can write `rows` rows of this download as an Excel file. */
export function fitsInExcel(level: DownloadLevel, rows: number): boolean {
  return rows + 1 <= MAX_XLSX_ROWS && rows * XLSX_COLUMNS[level] <= MAX_XLSX_CELLS;
}
