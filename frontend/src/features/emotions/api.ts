import { API_BASE_URL, api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import { listRuns, type Run } from "../../shared/runs";

export type PopulationScores = components["schemas"]["PopulationScores"];
export type PopulationScoresList = components["schemas"]["PopulationScoresList"];
export type AuthorScoresPage = components["schemas"]["AuthorScoresPage"];

/** What a download holds: each post, each author or each population. */
export type DownloadLevel = "posts" | "authors" | "populations";

/** The emotions runs of the project, newest first. */
export async function listEmotionRuns(projectId: number): Promise<Run[]> {
  return (await listRuns(projectId)).filter((run) => run.type === "emotions");
}

/** The dataset an emotions run scored, or null when its params don't say. */
export function runDatasetId(run: Run): number | null {
  return typeof run.params.dataset_id === "number" ? run.params.dataset_id : null;
}

/**
 * Starts the run in the background. A 404 `dataset_not_found`, a 409
 * `active_job_limit_reached` or a 503 `queue_unavailable`.
 */
export function startEmotionRun(projectId: number, datasetId: number): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/emotions/runs", {
      params: { path: { project_id: projectId } },
      body: { dataset_id: datasetId },
    }),
  );
}

/** Every population's mean scores for a succeeded run, the authors without one last. */
export function getPopulationScores(
  projectId: number,
  runId: number,
): Promise<PopulationScoresList> {
  return unwrap(
    api.GET("/api/projects/{project_id}/emotions/runs/{job_id}/populations", {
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

/** A link the browser opens as a download; it sends the session cookie, as the page's origin. */
export function downloadUrl(
  projectId: number,
  runId: number,
  level: DownloadLevel,
  format: "csv" | "xlsx",
): string {
  const path =
    level === "posts"
      ? `/api/projects/${projectId}/jobs/${runId}/results`
      : `/api/projects/${projectId}/emotions/runs/${runId}/${level}/download`;
  return `${API_BASE_URL}${path}?format=${format}`;
}
