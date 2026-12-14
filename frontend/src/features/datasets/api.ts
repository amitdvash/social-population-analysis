import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";

/** Why ingestion dropped a row. */
export type RejectionReason = components["schemas"]["RejectionReason"];

/** What ingestion did with the two files. */
export type IngestionReport = components["schemas"]["IngestionReport"];

export type DatasetOut = components["schemas"]["DatasetOut"];

/** What the dataset page charts: posts over time and authors by number of posts. */
export type DatasetStats = components["schemas"]["DatasetStatsOut"];

/** Which column of each file holds each field. */
export type ColumnMapping = components["schemas"]["ColumnMapping"];

type UploadBody =
  components["schemas"]["Body_upload_dataset_api_projects__project_id__datasets_post"];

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

/** A 404 when the dataset isn't in this project. */
export function getDatasetStats(projectId: number, datasetId: number): Promise<DatasetStats> {
  return unwrap(
    api.GET("/api/projects/{project_id}/datasets/{dataset_id}/stats", {
      params: { path: { project_id: projectId, dataset_id: datasetId } },
    }),
  );
}

export type DatasetUpload = {
  name: string;
  authorsFile: File;
  postsFile: File;
  mapping: ColumnMapping;
};

/**
 * Uploads both files and converts them; the answer carries the ingestion report. A taken
 * name is a 409, a file over 5 GB a 413, and a bad mapping or unreadable CSV a 422.
 */
export function uploadDataset(projectId: number, upload: DatasetUpload): Promise<DatasetOut> {
  const form = new FormData();
  form.append("name", upload.name);
  form.append("authors_file", upload.authorsFile);
  form.append("posts_file", upload.postsFile);
  form.append("mapping", JSON.stringify(upload.mapping));
  return unwrap(
    api.POST("/api/projects/{project_id}/datasets", {
      params: { path: { project_id: projectId } },
      // The generated type says string for the files (OpenAPI's binary format); openapi-fetch
      // sends a FormData as it is.
      body: form as unknown as UploadBody,
    }),
  );
}
