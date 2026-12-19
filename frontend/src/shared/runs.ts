import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";
import type { Status } from "../design-system";
import { fetchAllPages } from "./fetchAllPages";

export type RunStatus = components["schemas"]["JobStatus"];

/** One background run of an analysis, as the API's job. */
export type Run = components["schemas"]["JobOut"];

/** How often an open run page or list asks the server again while a run is active. */
export const REFRESH_MS = 5000;

export const isActive = (run: Run) => run.status === "queued" || run.status === "running";

/** Every run in the project, newest first. */
export function listRuns(projectId: number): Promise<Run[]> {
  return fetchAllPages((page, pageSize) =>
    unwrap(
      api.GET("/api/projects/{project_id}/jobs", {
        params: { path: { project_id: projectId }, query: { page, page_size: pageSize } },
      }),
    ),
  );
}

/** The dataset a run analyzed, or null when its params don't say. */
export function runDatasetId(run: Run): number | null {
  return typeof run.params.dataset_id === "number" ? run.params.dataset_id : null;
}

/**
 * The badge for a run: an interrupted run has the failed style with its own label, and a
 * cancelled one the neutral queued style, since the kit has no cancelled state.
 */
export function badgeFor(status: Run["status"]): { status: Status; label?: string } {
  if (status === "succeeded") return { status: "done" };
  if (status === "interrupted") return { status: "failed", label: "Interrupted" };
  if (status === "cancelled") return { status: "queued", label: "Cancelled" };
  return { status };
}

/** Whole percent of the run's batches finished; 0 while the total is not known. */
export function percentDone(run: Run): number {
  if (run.status === "succeeded") return 100;
  const { done, total } = run.progress;
  if (total === null || total === 0) return 0;
  return Math.min(100, Math.floor((done / total) * 100));
}
