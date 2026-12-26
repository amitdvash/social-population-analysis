import { API_BASE_URL, api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import type { DatasetOut } from "../../shared/datasets";
import { listRuns, type ListedRun, type Run } from "../../shared/runs";

export type PopulationScores = components["schemas"]["PopulationScores"];
export type PopulationScoresList = components["schemas"]["PopulationScoresList"];
export type AuthorScoresPage = components["schemas"]["AuthorScoresPage"];
export type PopulationScoresOverTime = components["schemas"]["PopulationScoresOverTime"];
export type PopulationPeriodScores = components["schemas"]["PopulationPeriodScores"];
export type Resolution = components["schemas"]["Resolution"];
export type Weighting = components["schemas"]["Weighting"];
export type PostDaysResponse = components["schemas"]["PostDays"];
type PopulationChoice = components["schemas"]["PopulationChoice"];

/**
 * Which periods: their length, and optional first and last days (YYYY-MM-DD, in UTC), and how
 * a population's score weighs its posts.
 */
export type OverTimeQuery = {
  resolution: Resolution;
  from?: string;
  to?: string;
  weighting: Weighting;
};

/** What a download holds: each post, each author or each population. */
export type DownloadLevel = "posts" | "authors" | "populations";

/** The emotions runs of the project, newest first. */
export async function listEmotionRuns(projectId: number): Promise<ListedRun[]> {
  return (await listRuns(projectId)).filter((run) => run.type === "emotions");
}

/** The dataset an emotions run scored, or null when its params don't say. */
export function runDatasetId(run: Run): number | null {
  return typeof run.params.dataset_id === "number" ? run.params.dataset_id : null;
}

const isPopulationChoice = (value: unknown): value is PopulationChoice =>
  typeof value === "object" &&
  value !== null &&
  "population" in value &&
  (typeof value.population === "string" || value.population === null);

/**
 * How many authors a run analyzes, from its dataset's report, for a run that recorded no
 * count: every author of its dataset, or the populations its params chose, each in full or as
 * a sample of at most its size. Null for a run with post filters, which the report can't count.
 */
export function runAuthorCount(run: Run, report: DatasetOut["report"]): number | null {
  const { populations, post_filters } = run.params;
  if (Array.isArray(post_filters)) return null;
  if (!Array.isArray(populations)) return report.authors_kept;
  return populations.filter(isPopulationChoice).reduce((total, choice) => {
    const groupSize =
      choice.population === null
        ? // In a dataset without populations, its authors are one group without a name.
          report.population_counts === null
          ? report.authors_kept
          : (report.authors_without_population ?? 0)
        : (report.population_counts?.[choice.population] ?? 0);
    const sample = typeof choice.authors === "number" ? choice.authors : groupSize;
    return total + Math.min(sample, groupSize);
  }, 0);
}

/**
 * Starts the run in the background. A 404 `dataset_not_found`, a 409
 * `active_job_limit_reached`, a 409 `same_run_active` naming the identical run still active
 * in `details.run_id`, or a 503 `queue_unavailable`.
 */
export function startEmotionRun(projectId: number, datasetId: number): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/emotions/runs", {
      params: { path: { project_id: projectId } },
      body: { dataset_id: datasetId },
    }),
  );
}

/**
 * Every population's mean scores for a succeeded run, the authors without one last, each
 * author or each post counting once.
 */
export function getPopulationScores(
  projectId: number,
  runId: number,
  weighting: Weighting,
): Promise<PopulationScoresList> {
  return unwrap(
    api.GET("/api/projects/{project_id}/emotions/runs/{job_id}/populations", {
      params: { path: { project_id: projectId, job_id: runId }, query: { weighting } },
    }),
  );
}

/** The UTC days of the run's first and last scored post, the same for either weighting. */
export function getPostDays(projectId: number, runId: number): Promise<PostDaysResponse> {
  return unwrap(
    api.GET("/api/projects/{project_id}/emotions/runs/{job_id}/post-days", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}

/** One page of the run's authors; `page` counts from 1. */
export function getAuthorScores(
  projectId: number,
  runId: number,
  page: number,
  pageSize: number,
): Promise<AuthorScoresPage> {
  return unwrap(
    api.GET("/api/projects/{project_id}/emotions/runs/{job_id}/authors", {
      params: {
        path: { project_id: projectId, job_id: runId },
        query: { page, page_size: pageSize },
      },
    }),
  );
}

/**
 * A link the browser opens as a download; it sends the session cookie, as the page's origin.
 * Only the populations' file is weighted.
 */
export function downloadUrl(
  projectId: number,
  runId: number,
  level: DownloadLevel,
  format: "csv" | "xlsx",
  weighting: Weighting,
): string {
  const path =
    level === "posts"
      ? `/api/projects/${projectId}/jobs/${runId}/results`
      : `/api/projects/${projectId}/emotions/runs/${runId}/${level}/download`;
  const weighted = level === "populations" ? `&weighting=${weighting}` : "";
  return `${API_BASE_URL}${path}?format=${format}${weighted}`;
}

/**
 * Every population's mean scores in each period with posts, by period then population. A 422
 * for a bad resolution or dates, a 404 for a run of another project and a 409 for one that
 * hasn't finished.
 */
export function getPopulationScoresOverTime(
  projectId: number,
  runId: number,
  query: OverTimeQuery,
): Promise<PopulationScoresOverTime> {
  return unwrap(
    api.GET("/api/projects/{project_id}/emotions/runs/{job_id}/populations/over-time", {
      params: { path: { project_id: projectId, job_id: runId }, query },
    }),
  );
}

/** The link to the scores over time as a file, with every score and population. */
export function overTimeDownloadUrl(
  projectId: number,
  runId: number,
  query: OverTimeQuery,
  format: "csv" | "xlsx",
): string {
  const params = new URLSearchParams({ format, resolution: query.resolution });
  if (query.from) params.set("from", query.from);
  if (query.to) params.set("to", query.to);
  params.set("weighting", query.weighting);
  return `${API_BASE_URL}/api/projects/${projectId}/emotions/runs/${runId}/populations/over-time/download?${params}`;
}
