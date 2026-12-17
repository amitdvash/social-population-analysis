import { API_BASE_URL, api, unwrap } from "../../api/client";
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

export type RunSummary = components["schemas"]["RunSummaryOut"];

export type QuestionnaireResults = {
  run: QuestionnaireRun;
  /** null while the run has no results: it is active, or it stopped. */
  summary: RunSummary | null;
  choices: RunChoices;
};

/** A questionnaire run with its scores. */
export async function getQuestionnaireResults(
  projectId: number,
  runId: number,
): Promise<QuestionnaireResults> {
  const path = { project_id: projectId, job_id: runId };
  const [run, choices] = await Promise.all([
    unwrap(api.GET("/api/projects/{project_id}/jobs/{job_id}", { params: { path } })),
    loadRunChoices(projectId),
  ]);
  const summary =
    run.status === "succeeded"
      ? await unwrap(
          api.GET("/api/projects/{project_id}/questionnaire-runs/{job_id}/summary", {
            params: { path },
          }),
        )
      : null;
  return { run: { ...run, params: run.params as RunParams }, summary, choices };
}

export type AuthorScoresPage = components["schemas"]["Page_AuthorScoresOut_"];

/** One page of a finished run's authors, by author id, with their trait scores. */
export function getAuthorScores(
  projectId: number,
  runId: number,
  page: number,
  pageSize: number,
): Promise<AuthorScoresPage> {
  return unwrap(
    api.GET("/api/projects/{project_id}/questionnaire-runs/{job_id}/authors", {
      params: {
        path: { project_id: projectId, job_id: runId },
        query: { page, page_size: pageSize },
      },
    }),
  );
}

/** A link the browser opens as a download; it sends the session cookie, as the page's origin. */
export function scoresDownloadUrl(
  projectId: number,
  runId: number,
  format: "csv" | "xlsx",
): string {
  return `${API_BASE_URL}/api/projects/${projectId}/questionnaire-runs/${runId}/scores?format=${format}`;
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

// Mocks from here on, for the library screens. The shapes follow the Figma screens.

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
