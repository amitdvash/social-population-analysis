import { api, unwrap } from "../../api/client";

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

/**
 * Deletes a run with its results and history. A 409 `job_not_deletable` for a run that has not
 * ended for good, or `job_still_stopping` while a cancelled one finishes its batch.
 */
export async function deleteRun(projectId: number, runId: number): Promise<void> {
  await unwrap(
    api.DELETE("/api/projects/{project_id}/jobs/{job_id}", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}
