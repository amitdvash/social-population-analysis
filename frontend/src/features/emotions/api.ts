// Mocks for the emotions module (backend emotions/, not built yet). The shapes follow the
// Figma screens; the API contract is agreed when the module is designed.

/** A dataset the page can show, with the population comparisons its authors allow. */
export type EmotionDataset = {
  id: number;
  name: string;
  posts: number;
  comparisons: string[];
};

export type EmotionResults = {
  posts_analysed: number;
  authors: number;
  /** e.g. "2,310 doctors · 1,810 nurses". */
  authors_note: string;
  model: string;
  model_note: string;
  populations: string[];
  /** Top emotions, with each population's average share of it, in percent. */
  emotions: { emotion: string; shares: number[] }[];
  authors_scores: { author_id: string; population: string; fear: number; sadness: number }[];
};

export const EMOTION_MODELS = [
  { id: "goemotions", label: "GoEmotions classifier (27 emotions + neutral)" },
];

const MOCK_DATASETS: EmotionDataset[] = [
  { id: 2, name: "covid_healthcare_workers", posts: 812430, comparisons: ["Doctors vs Nurses"] },
  { id: 1, name: "pandora_v1", posts: 3104552, comparisons: [] },
];

const MOCK_RESULTS: EmotionResults = {
  posts_analysed: 812430,
  authors: 4120,
  authors_note: "2,310 doctors · 1,810 nurses",
  model: "GoEmotions",
  model_note: "27 emotions + neutral · last run 1 Dec 2026",
  populations: ["Doctors", "Nurses"],
  emotions: [
    { emotion: "Fear", shares: [6.1, 7.4] },
    { emotion: "Sadness", shares: [5.2, 6.8] },
    { emotion: "Nervousness", shares: [4.0, 5.1] },
    { emotion: "Gratitude", shares: [4.8, 4.1] },
    { emotion: "Optimism", shares: [3.5, 2.9] },
    { emotion: "Anger", shares: [3.1, 3.6] },
    { emotion: "Disappointment", shares: [2.9, 3.4] },
    { emotion: "Joy", shares: [2.2, 1.9] },
  ],
  authors_scores: [
    { author_id: "u_30418", population: "Nurses", fear: 0.21, sadness: 0.17 },
    { author_id: "u_77320", population: "Nurses", fear: 0.19, sadness: 0.22 },
    { author_id: "u_10577", population: "Doctors", fear: 0.18, sadness: 0.09 },
    { author_id: "u_52066", population: "Nurses", fear: 0.17, sadness: 0.14 },
    { author_id: "u_48213", population: "Doctors", fear: 0.16, sadness: 0.12 },
    { author_id: "u_02941", population: "Doctors", fear: 0.15, sadness: 0.11 },
    { author_id: "u_66105", population: "Nurses", fear: 0.15, sadness: 0.19 },
  ],
};

export async function listEmotionDatasets(projectId: number): Promise<EmotionDataset[]> {
  void projectId;
  return MOCK_DATASETS;
}

/** null when emotion analysis hasn't run on the dataset yet. */
export async function getEmotions(
  projectId: number,
  datasetId: number,
): Promise<EmotionResults | null> {
  void projectId;
  return datasetId === MOCK_DATASETS[0].id ? MOCK_RESULTS : null;
}

/** Starts the analysis in the background; it then shows on Runs. */
export async function startEmotionRun(
  projectId: number,
  datasetId: number,
  modelId: string,
): Promise<void> {
  void projectId;
  if (!MOCK_DATASETS.some((dataset) => dataset.id === datasetId)) throw new Error("404");
  if (!EMOTION_MODELS.some((model) => model.id === modelId)) throw new Error("422");
}
