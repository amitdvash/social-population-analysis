import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import { fetchAllPages } from "../../shared/fetchAllPages";

type Run = components["schemas"]["JobOut"];

export type RunParams = components["schemas"]["QuestionnaireRunParams"];

/** One background run of a questionnaire, as the API's job with its own parameters. */
export type QuestionnaireRun = Omit<Run, "params"> & { params: RunParams };

/** What a run can be started with; the runs list also takes its names from here. */
export type RunChoices = {
  questionnaires: components["schemas"]["QuestionnaireOut"][];
  models: components["schemas"]["ModelOut"][];
  datasets: components["schemas"]["DatasetOut"][];
};

export async function loadRunChoices(projectId: number): Promise<RunChoices> {
  const [questionnaires, models, datasets] = await Promise.all([
    unwrap(api.GET("/api/questionnaires")),
    unwrap(api.GET("/api/questionnaires/models")),
    fetchAllPages((page, pageSize) =>
      unwrap(
        api.GET("/api/projects/{project_id}/datasets", {
          params: { path: { project_id: projectId }, query: { page, page_size: pageSize } },
        }),
      ),
    ),
  ]);
  return { questionnaires, models, datasets };
}

/** The project's questionnaire runs, newest first. */
export async function listQuestionnaireRuns(projectId: number): Promise<QuestionnaireRun[]> {
  const runs = await fetchAllPages((page, pageSize) =>
    unwrap(
      api.GET("/api/projects/{project_id}/questionnaire-runs", {
        params: { path: { project_id: projectId }, query: { page, page_size: pageSize } },
      }),
    ),
  );
  // The API types a job's params loosely, since every job type shares them.
  return runs.map((run) => ({ ...run, params: run.params as RunParams }));
}

/**
 * Starts the run in the background. A 409 `active_job_limit_reached` or a 503
 * `queue_unavailable`.
 */
export function startQuestionnaireRun(projectId: number, params: RunParams): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/questionnaire-runs", {
      params: { path: { project_id: projectId } },
      body: params,
    }),
  );
}

export type OutsideModel = {
  model: string;
  label: string;
  /** US dollars per million tokens. */
  input_price: number;
  output_price: number;
};

/**
 * Mock until OpenRouter is connected (#69): a few of its models, with the prices its public
 * model list showed on 17 Dec 2026.
 */
export const OPENROUTER_MODELS: OutsideModel[] = [
  {
    model: "meta-llama/llama-3.1-8b-instruct",
    label: "Llama 3.1 8B",
    input_price: 0.05,
    output_price: 0.08,
  },
  {
    model: "anthropic/claude-haiku-5.5",
    label: "Claude Haiku 5.5",
    input_price: 0.1,
    output_price: 0.5,
  },
  { model: "openai/gpt-4o-mini", label: "GPT-4o mini", input_price: 0.15, output_price: 0.6 },
  {
    model: "meta-llama/llama-3.3-70b-instruct",
    label: "Llama 3.3 70B",
    input_price: 0.59,
    output_price: 0.79,
  },
];

// Mocks from here on, for the library and the results screens. The shapes follow the Figma
// screens.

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

export async function getQuestionnaireResults(
  projectId: number,
  runId: number,
): Promise<QuestionnaireResults> {
  void projectId;
  return {
    run_id: runId,
    questionnaire: "PHQ-9",
    dataset_name: "covid_healthcare_workers",
    llm: "free",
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
      { label: "Questionnaire", value: "PHQ-9 · version 1" },
      { label: "Dataset", value: "covid_healthcare_workers" },
      { label: "Posts per author", value: "20 · random sample · seed 42" },
      { label: "LLM", value: "OpenRouter · free model · temperature 0" },
      { label: "Prompt version", value: "v3" },
    ],
  };
}
