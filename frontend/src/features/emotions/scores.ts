import type { DownloadLevel, PopulationScores } from "./api";

export const POLARITY_KEY = "polarity";
const NEUTRAL_KEY = "emotion_neutral";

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

/** The scores the chart draws, as bars from 0 to 1. */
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

// backend/src/shared/export.py: an Excel file holds up to MAX_XLSX_CELLS cells (rows x
// columns) and, with its header row, MAX_XLSX_ROWS rows.
export const MAX_XLSX_CELLS = 2_000_000;
const MAX_XLSX_ROWS = 1_048_576;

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
  return rows + 1 <= MAX_XLSX_ROWS && rows * columnsOf(level, keys) <= MAX_XLSX_CELLS;
}
