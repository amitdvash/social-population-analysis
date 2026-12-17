import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";

export type DatasetOut = components["schemas"]["DatasetOut"];

// The backend's largest page (shared/schemas.py MAX_PAGE_SIZE).
const PAGE_SIZE = 100;

/** The project's datasets, newest first. */
export async function listDatasets(projectId: number): Promise<DatasetOut[]> {
  const datasets: DatasetOut[] = [];
  for (let page = 1; ; page++) {
    const result = await unwrap(
      api.GET("/api/projects/{project_id}/datasets", {
        params: { path: { project_id: projectId }, query: { page, page_size: PAGE_SIZE } },
      }),
    );
    datasets.push(...result.items);
    if (datasets.length >= result.total || result.items.length === 0) return datasets;
  }
}
