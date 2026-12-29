import { API_BASE_URL, api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import { fetchAllPages } from "../../shared/fetchAllPages";

type Run = components["schemas"]["JobOut"];

export type RunParams = components["schemas"]["QuestionnaireRunParams"];

export type PopulationChoice = components["schemas"]["PopulationChoice"];

/** One background run of a questionnaire, as the API's job with its own parameters. */
export type QuestionnaireRun = Omit<Run, "params"> & { params: RunParams };

/** What a run can be started with; the runs list also takes its names from here. */
export type RunChoices = {
  questionnaires: components["schemas"]["QuestionnaireOut"][];
  models: components["schemas"]["ModelOut"][];
  datasets: components["schemas"]["DatasetOut"][];
  limits: components["schemas"]["RunLimitsOut"];
};

export type Questionnaire = components["schemas"]["QuestionnaireOut"];

/** The questionnaires any project can run. */
export const listQuestionnaires = (): Promise<Questionnaire[]> =>
  unwrap(api.GET("/api/questionnaires"));

export async function loadRunChoices(projectId: number): Promise<RunChoices> {
  const [questionnaires, models, limits, datasets] = await Promise.all([
    listQuestionnaires(),
    unwrap(api.GET("/api/questionnaires/models")),
    unwrap(api.GET("/api/questionnaires/run-limits")),
    fetchAllPages((page, pageSize) =>
      unwrap(
        api.GET("/api/projects/{project_id}/datasets", {
          params: { path: { project_id: projectId }, query: { page, page_size: pageSize } },
        }),
      ),
    ),
  ]);
  return { questionnaires, models, datasets, limits };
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

/** What each allowed provider lists now, or why it could not be read. */
export type ModelList = components["schemas"]["ModelListOut"];

/** The models the user may add to their own list, from every allowed provider. */
export const listAddableModels = (): Promise<ModelList[]> =>
  unwrap(api.GET("/api/questionnaires/addable-models"));

/** The first part of the key of `loadRunChoices`; the second is the project. */
export const RUN_CHOICES_KEY = ["questionnaireRunChoices"];

type ModelName = components["schemas"]["AddModelIn"];

export async function addModel(model: ModelName): Promise<void> {
  await unwrap(api.POST("/api/questionnaires/added-models", { body: model }));
}

export async function removeModel(model: ModelName): Promise<void> {
  await unwrap(api.DELETE("/api/questionnaires/added-models", { params: { query: model } }));
}

/**
 * Starts the run in the background. A 409 `active_job_limit_reached`, or a 503
 * `llm_model_unavailable` or `queue_unavailable`.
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

export type NewQuestionnaire = {
  name: string;
  measures: string;
  items: string[];
  scale_min: number;
  scale_max: number;
  scale_labels: string;
  scoring_rule: "sum" | "mean";
  is_public: boolean;
};

/** Mock until questionnaires are saved in the database (#186); no page links to its form. */
export async function createQuestionnaire(questionnaire: NewQuestionnaire): Promise<void> {
  await Promise.resolve(questionnaire);
}
