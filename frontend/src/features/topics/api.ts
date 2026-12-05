// Mocks for the topics module (backend topics/, not built yet). The shapes follow the
// Figma screens; the API contract is agreed when the module is designed.

/** A dataset the page can show, with the population comparisons its authors allow. */
export type TopicDataset = {
  id: number;
  name: string;
  posts: number;
  comparisons: string[];
};

export type Topic = {
  id: number;
  keywords: string;
  posts: number;
  /** Each population's share of its posts in this topic, in percent. */
  shares: number[];
  /** Position on the topic map, 0 to 1 on each axis; close topics are similar. */
  x: number;
  y: number;
};

export type TopicResults = {
  topics_found: number;
  min_topic_size: number;
  posts_in_topics: number;
  posts_total: number;
  model: string;
  model_note: string;
  populations: string[];
  /** The largest topics, biggest first. */
  topics: Topic[];
};

export type TopicRunSettings = {
  datasetId: number;
  minTopicSize: number;
  /** null lets BERTopic choose. */
  topicCount: number | null;
  seed: number;
  removeStopWords: boolean;
};

const MOCK_DATASETS: TopicDataset[] = [
  { id: 2, name: "covid_healthcare_workers", posts: 812430, comparisons: ["Doctors vs Nurses"] },
  { id: 1, name: "pandora_v1", posts: 3104552, comparisons: [] },
];

const MOCK_RESULTS: TopicResults = {
  topics_found: 42,
  min_topic_size: 50,
  posts_in_topics: 703118,
  posts_total: 812430,
  model: "BERTopic",
  model_note: "Sentence embeddings · last run 1 Dec 2026",
  populations: ["Doctors", "Nurses"],
  topics: [
    {
      id: 1,
      keywords: "shift, hours, sleep, tired",
      posts: 48210,
      shares: [4.9, 7.1],
      x: 0.3,
      y: 0.26,
    },
    {
      id: 2,
      keywords: "vaccine, dose, booster, appointment",
      posts: 41733,
      shares: [6.2, 4.0],
      x: 0.66,
      y: 0.2,
    },
    {
      id: 3,
      keywords: "patients, icu, beds, ventilator",
      posts: 39904,
      shares: [5.8, 4.3],
      x: 0.52,
      y: 0.53,
    },
    {
      id: 4,
      keywords: "masks, ppe, shortage, n95",
      posts: 31227,
      shares: [3.6, 4.4],
      x: 0.8,
      y: 0.58,
    },
    {
      id: 5,
      keywords: "family, kids, home, quarantine",
      posts: 27615,
      shares: [2.9, 3.8],
      x: 0.22,
      y: 0.68,
    },
    {
      id: 6,
      keywords: "burnout, quit, staffing, pay",
      posts: 22480,
      shares: [1.7, 4.6],
      x: 0.36,
      y: 0.83,
    },
    {
      id: 7,
      keywords: "testing, swab, results, positive",
      posts: 9800,
      shares: [1.3, 1.1],
      x: 0.8,
      y: 0.83,
    },
    {
      id: 8,
      keywords: "news, briefing, cases, update",
      posts: 8100,
      shares: [1.0, 0.9],
      x: 0.12,
      y: 0.44,
    },
    {
      id: 9,
      keywords: "students, residency, exams, match",
      posts: 7400,
      shares: [1.4, 0.3],
      x: 0.93,
      y: 0.33,
    },
    {
      id: 10,
      keywords: "prayers, thanks, heroes, support",
      posts: 6300,
      shares: [0.6, 0.9],
      x: 0.58,
      y: 0.83,
    },
  ],
};

export async function listTopicDatasets(projectId: number): Promise<TopicDataset[]> {
  void projectId;
  return MOCK_DATASETS;
}

/** null when topic modeling hasn't run on the dataset yet. */
export async function getTopics(
  projectId: number,
  datasetId: number,
): Promise<TopicResults | null> {
  void projectId;
  return datasetId === MOCK_DATASETS[0].id ? MOCK_RESULTS : null;
}

/** Starts topic modeling in the background; it then shows on Runs. */
export async function startTopicRun(projectId: number, settings: TopicRunSettings): Promise<void> {
  void projectId;
  if (!MOCK_DATASETS.some((dataset) => dataset.id === settings.datasetId)) throw new Error("404");
}
