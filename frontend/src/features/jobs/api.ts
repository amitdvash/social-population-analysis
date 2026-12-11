import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";

export type RunStatus = components["schemas"]["JobStatus"];

/** One background run of an analysis, as the API's job. */
export type Run = components["schemas"]["JobOut"];

// The backend's largest page (shared/schemas.py MAX_PAGE_SIZE).
const PAGE_SIZE = 100;

/** Every run in the project, newest first. */
export async function listRuns(projectId: number): Promise<Run[]> {
  const runs: Run[] = [];
  for (let page = 1; ; page++) {
    const result = await unwrap(
      api.GET("/api/projects/{project_id}/jobs", {
        params: { path: { project_id: projectId }, query: { page, page_size: PAGE_SIZE } },
      }),
    );
    // A run created between two requests pushes a row from one page onto the next.
    runs.push(...result.items.filter((item) => !runs.some((run) => run.id === item.id)));
    if (runs.length >= result.total || result.items.length === 0) return runs;
  }
}

/** Queued and running runs, the count on the Runs menu item. */
export async function countActiveRuns(projectId: number): Promise<number> {
  const result = await unwrap(
    api.GET("/api/projects/{project_id}/jobs", {
      params: {
        path: { project_id: projectId },
        query: { status: ["queued", "running"], page_size: 1 },
      },
    }),
  );
  return result.total;
}

/** A 404 `job_not_found` for a run that is not in this project. */
export function getRun(projectId: number, runId: number): Promise<Run> {
  return unwrap(
    api.GET("/api/projects/{project_id}/jobs/{job_id}", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}

/**
 * Continues a failed or interrupted run from its last finished batch. A 409
 * `active_job_limit_reached` or `job_not_resumable`, or a 503 `queue_unavailable`.
 */
export function resumeRun(projectId: number, runId: number): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/jobs/{job_id}/resume", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}
