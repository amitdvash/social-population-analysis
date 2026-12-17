import { api, unwrap } from "../../api/client";
import type { Run } from "../../shared/runs";

export { listRuns } from "../../shared/runs";
export type { Run, RunStatus } from "../../shared/runs";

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

/**
 * Stops a queued or running run. A 409 `job_not_cancellable` for a run that already
 * finished.
 */
export function cancelRun(projectId: number, runId: number): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/jobs/{job_id}/cancel", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}
