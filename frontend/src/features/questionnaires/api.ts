// Mocks for the questionnaires module (backend questionnaires/, not built yet). The shapes
// follow the Figma screens; the API contract is agreed when the module is designed.

export type RunStatus = "queued" | "running" | "done" | "doneWithSkipped" | "failed";

/** A validated questionnaire in the lab's library. */
export type Questionnaire = {
  id: number;
  name: string;
  measures: string;
  items: string[];
  scale_min: number;
  scale_max: number;
  is_public: boolean;
  added_by: string;
  /** True when the current user added it, for the library's "Mine" tab. */
  is_mine: boolean;
};

export type NewQuestionnaire = Omit<Questionnaire, "id" | "added_by" | "is_mine"> & {
  scale_labels: string;
  scoring_rule: "sum" | "mean";
};

/** One questionnaire run in a project. */
export type QuestionnaireRun = {
  id: number;
  questionnaire: string;
  measures: string;
  dataset_name: string;
  authors_scored: number;
  authors_total: number;
  llm: "free" | "paid";
  status: RunStatus;
  /** ISO 8601 date and time, with a timezone. */
  started_at: string;
};

export type RunSettings = {
  questionnaireId: number;
  datasetId: number;
  /** "all", a population name, or "sample". */
  authors: string;
  postsPerAuthor: number;
  llm: "free" | "paid";
};

/** A dataset the run form offers, with the populations its authors are split into. */
export type RunDataset = {
  id: number;
  name: string;
  authors: number;
  populations: { name: string; authors: number }[];
};

/** What a paid run would cost, shown before it starts. */
export type CostEstimate = { posts_sent: number; input_tokens: number; cost_usd: number };

export type PopulationResult = { name: string; authors: number; mean_score: number; band: string };

export type QuestionnaireResults = {
  run_id: number;
  questionnaire: string;
  dataset_name: string;
  llm: "free" | "paid";
  prompt_version: string;
  /** ISO 8601 date and time, with a timezone. */
  finished_at: string;
  authors_scored: number;
  authors_total: number;
  not_enough_data: number;
  populations: PopulationResult[];
  /** Severity bands with the share of each population's authors in them, in percent. */
  distribution: { band: string; shares: number[] }[];
  answer_labels: string[];
  /** Per item, per population: the share of each answer, in percent. */
  items: { text: string; shares: number[][] }[];
  authors: { author_id: string; population: string; score: number; band: string }[];
  parameters: { label: string; value: string }[];
};

/** Sample authors per population, the size of the "Random sample" choice. */
export const SAMPLE_SIZE = 500;
// Rough averages for the estimates: tokens in one post and the prompt around each author.
const TOKENS_PER_POST = 110;
const PAID_USD_PER_MILLION_TOKENS = 1.567;

let mockQuestionnaires: Questionnaire[] = [
  {
    id: 1,
    name: "PHQ-9",
    measures: "Depression",
    items: [
      "Little interest or pleasure in doing things",
      "Feeling down, depressed, or hopeless",
      "Trouble falling or staying asleep, or sleeping too much",
      "Feeling tired or having little energy",
      "Poor appetite or overeating",
      "Feeling bad about yourself",
      "Trouble concentrating on things",
      "Moving or speaking slowly, or being fidgety or restless",
      "Thoughts that you would be better off dead, or of hurting yourself",
    ],
    scale_min: 0,
    scale_max: 3,
    is_public: true,
    added_by: "Noa Tal",
    is_mine: false,
  },
  {
    id: 2,
    name: "GAD-7",
    measures: "Anxiety",
    items: [
      "Feeling nervous, anxious, or on edge",
      "Not being able to stop or control worrying",
      "Worrying too much about different things",
      "Trouble relaxing",
      "Being so restless that it is hard to sit still",
      "Becoming easily annoyed or irritable",
      "Feeling afraid as if something awful might happen",
    ],
    scale_min: 0,
    scale_max: 3,
    is_public: true,
    added_by: "Noa Tal",
    is_mine: false,
  },
  {
    id: 3,
    name: "PSS-10",
    measures: "Perceived stress",
    items: Array.from({ length: 10 }, (_, index) => `Stress item ${index + 1}`),
    scale_min: 0,
    scale_max: 4,
    is_public: true,
    added_by: "Dana Levi",
    is_mine: false,
  },
  {
    id: 4,
    name: "BFI-10",
    measures: "Personality (Big Five)",
    items: Array.from({ length: 10 }, (_, index) => `Personality item ${index + 1}`),
    scale_min: 1,
    scale_max: 5,
    is_public: true,
    added_by: "Noa Tal",
    is_mine: false,
  },
  {
    id: 5,
    name: "Burnout screener (draft)",
    measures: "Burnout",
    items: Array.from({ length: 8 }, (_, index) => `Burnout item ${index + 1}`),
    scale_min: 0,
    scale_max: 6,
    is_public: false,
    added_by: "Omri Hershkovich",
    is_mine: true,
  },
];

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString();

let mockRuns: QuestionnaireRun[] = [
  {
    id: 14,
    questionnaire: "PHQ-9",
    measures: "Depression",
    dataset_name: "covid_healthcare_workers",
    authors_scored: 1240,
    authors_total: 4120,
    llm: "free",
    status: "running",
    started_at: hoursAgo(1),
  },
  {
    id: 13,
    questionnaire: "GAD-7",
    measures: "Anxiety",
    dataset_name: "pandora_v1",
    authors_scored: 3350,
    authors_total: 10288,
    llm: "free",
    status: "failed",
    started_at: hoursAgo(26),
  },
  {
    id: 12,
    questionnaire: "PHQ-9",
    measures: "Depression",
    dataset_name: "pandora_v1",
    authors_scored: 10251,
    authors_total: 10288,
    llm: "paid",
    status: "done",
    started_at: "2026-11-29T10:00:00Z",
  },
  {
    id: 8,
    questionnaire: "PSS-10",
    measures: "Perceived stress",
    dataset_name: "covid_healthcare_workers",
    authors_scored: 4102,
    authors_total: 4120,
    llm: "free",
    status: "doneWithSkipped",
    started_at: "2026-11-25T10:00:00Z",
  },
];

const MOCK_DATASETS: RunDataset[] = [
  {
    id: 2,
    name: "covid_healthcare_workers",
    authors: 4120,
    populations: [
      { name: "Doctors", authors: 2310 },
      { name: "Nurses", authors: 1810 },
    ],
  },
  { id: 1, name: "pandora_v1", authors: 10288, populations: [] },
];

export async function listQuestionnaires(): Promise<Questionnaire[]> {
  return mockQuestionnaires;
}

export async function createQuestionnaire(questionnaire: NewQuestionnaire): Promise<Questionnaire> {
  const created: Questionnaire = {
    id: Math.max(...mockQuestionnaires.map((candidate) => candidate.id)) + 1,
    name: questionnaire.name,
    measures: questionnaire.measures,
    items: questionnaire.items,
    scale_min: questionnaire.scale_min,
    scale_max: questionnaire.scale_max,
    is_public: questionnaire.is_public,
    added_by: "Omri Hershkovich",
    is_mine: true,
  };
  mockQuestionnaires = [...mockQuestionnaires, created];
  return created;
}

export async function listQuestionnaireRuns(projectId: number): Promise<QuestionnaireRun[]> {
  void projectId;
  return mockRuns;
}

export async function listRunDatasets(projectId: number): Promise<RunDataset[]> {
  void projectId;
  return MOCK_DATASETS;
}

/** How many authors a run scores for the "Authors to score" choice. */
export function authorsToScore(dataset: RunDataset, authors: string): number {
  if (authors === "sample") return Math.min(SAMPLE_SIZE, dataset.authors);
  return (
    dataset.populations.find((population) => population.name === authors)?.authors ??
    dataset.authors
  );
}

export async function estimateCost(
  projectId: number,
  settings: RunSettings,
): Promise<CostEstimate> {
  void projectId;
  const dataset = MOCK_DATASETS.find((candidate) => candidate.id === settings.datasetId);
  if (!dataset) throw new Error("404");
  const posts = authorsToScore(dataset, settings.authors) * settings.postsPerAuthor;
  const tokens = posts * TOKENS_PER_POST;
  return {
    posts_sent: posts,
    input_tokens: tokens,
    cost_usd: (tokens / 1_000_000) * PAID_USD_PER_MILLION_TOKENS,
  };
}

/** Starts the run in the background; returns the new run's id, shown on Runs. */
export async function startQuestionnaireRun(
  projectId: number,
  settings: RunSettings,
): Promise<number> {
  void projectId;
  const questionnaire = mockQuestionnaires.find((item) => item.id === settings.questionnaireId);
  const dataset = MOCK_DATASETS.find((candidate) => candidate.id === settings.datasetId);
  if (!questionnaire || !dataset) throw new Error("404");
  const run: QuestionnaireRun = {
    id: Math.max(...mockRuns.map((candidate) => candidate.id)) + 1,
    questionnaire: questionnaire.name,
    measures: questionnaire.measures,
    dataset_name: dataset.name,
    authors_scored: 0,
    authors_total: authorsToScore(dataset, settings.authors),
    llm: settings.llm,
    status: "queued",
    started_at: new Date().toISOString(),
  };
  mockRuns = [run, ...mockRuns];
  return run.id;
}

export async function getQuestionnaireResults(
  projectId: number,
  runId: number,
): Promise<QuestionnaireResults> {
  void projectId;
  const run = mockRuns.find((candidate) => candidate.id === runId);
  if (!run) throw new Error("404");
  return {
    run_id: run.id,
    questionnaire: run.questionnaire,
    dataset_name: run.dataset_name,
    llm: run.llm,
    prompt_version: "v3",
    finished_at: "2026-12-02T16:00:00Z",
    authors_scored: 4102,
    authors_total: 4120,
    not_enough_data: 18,
    populations: [
      { name: "Doctors", authors: 2310, mean_score: 7.4, band: "mild" },
      { name: "Nurses", authors: 1792, mean_score: 9.1, band: "mild" },
    ],
    distribution: [
      { band: "Minimal (0–4)", shares: [38, 27] },
      { band: "Mild (5–9)", shares: [31, 33] },
      { band: "Moderate (10–14)", shares: [18, 22] },
      { band: "Mod. severe (15–19)", shares: [9, 12] },
      { band: "Severe (20–27)", shares: [4, 6] },
    ],
    answer_labels: ["Not at all", "Several days", "More than half the days", "Nearly every day"],
    items: [
      {
        text: "Little interest or pleasure in doing things",
        shares: [
          [46, 32, 14, 8],
          [38, 34, 18, 10],
        ],
      },
      {
        text: "Feeling down, depressed, or hopeless",
        shares: [
          [41, 35, 16, 8],
          [33, 36, 20, 11],
        ],
      },
      {
        text: "Trouble falling or staying asleep, or sleeping too much",
        shares: [
          [35, 33, 19, 13],
          [26, 32, 24, 18],
        ],
      },
    ],
    authors: [
      { author_id: "u_30418", population: "Nurses", score: 14, band: "Moderate" },
      { author_id: "u_77320", population: "Nurses", score: 11, band: "Moderate" },
      { author_id: "u_10577", population: "Doctors", score: 6, band: "Mild" },
      { author_id: "u_52066", population: "Nurses", score: 9, band: "Mild" },
      { author_id: "u_48213", population: "Doctors", score: 3, band: "Minimal" },
    ],
    parameters: [
      { label: "Questionnaire", value: `${run.questionnaire} · version 1` },
      { label: "Dataset", value: run.dataset_name },
      { label: "Posts per author", value: "20 · random sample · seed 42" },
      { label: "LLM", value: `OpenRouter · ${run.llm} model · temperature 0` },
      { label: "Prompt version", value: "v3" },
    ],
  };
}
