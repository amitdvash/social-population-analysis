import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";
import { fetchAllPages } from "./fetchAllPages";

export type RunStatus = components["schemas"]["JobStatus"];

/** One background run of an analysis, as the API's job. */
export type Run = components["schemas"]["JobOut"];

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
