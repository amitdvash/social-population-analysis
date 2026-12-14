import { API_BASE_URL, api, unwrap } from "../../api/client";
import type { components, paths } from "../../api/schema";

/** Why ingestion dropped a row. */
export type RejectionReason = components["schemas"]["RejectionReason"];

/** What ingestion did with the two files. */
export type IngestionReport = components["schemas"]["IngestionReport"];

export type DatasetOut = components["schemas"]["DatasetOut"];

/** What the dataset page charts: posts over time and authors by number of posts. */
export type DatasetStats = components["schemas"]["DatasetStatsOut"];

/** Which column of each file holds each field. */
export type ColumnMapping = components["schemas"]["ColumnMapping"];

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

// Typed against the generated paths, so a renamed route fails the typecheck.
const UPLOAD_PATH: keyof paths = "/api/projects/{project_id}/datasets";

export type DatasetUpload = {
  name: string;
  authorsFile: File;
  postsFile: File;
  mapping: ColumnMapping;
};

/**
 * Uploads both files and converts them; the answer carries the ingestion report. A taken
 * name is a 409, a file over 5 GB a 413, and a bad mapping or unreadable CSV a 422.
 * `onProgress` gets the share of the files sent so far, 0 to 1; at 1 the server converts.
 */
export function uploadDataset(
  projectId: number,
  upload: DatasetUpload,
  onProgress?: (sentFraction: number) => void,
): Promise<DatasetOut> {
  const form = new FormData();
  form.append("name", upload.name);
  form.append("authors_file", upload.authorsFile);
  form.append("posts_file", upload.postsFile);
  form.append("mapping", JSON.stringify(upload.mapping));

  // fetch can't report how much of a request body it has sent, so this one call uses
  // XMLHttpRequest. Its answer goes through unwrap like every other call.
  const call = new Promise<{ data?: DatasetOut; error?: unknown; response: Response }>(
    (resolve, reject) => {
      const request = new XMLHttpRequest();
      request.open("POST", API_BASE_URL + UPLOAD_PATH.replace("{project_id}", String(projectId)));
      request.withCredentials = true;
      request.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress?.(event.loaded / event.total);
      };
      // Fires once every byte is sent, even when the browser can't tell the size.
      request.upload.onload = () => onProgress?.(1);
      request.onload = () => {
        try {
          const response = new Response(request.responseText, { status: request.status });
          if (response.ok) {
            // Like fetch's response.json(): a success that isn't JSON is a SyntaxError.
            resolve({ data: JSON.parse(request.responseText) as DatasetOut, response });
          } else {
            resolve({ error: parseErrorBody(request.responseText), response });
          }
        } catch (error) {
          reject(error);
        }
      };
      // The error fetch gives when no answer arrives, so unwrap makes it a NetworkError.
      request.onerror =
        request.onabort =
        request.ontimeout =
          () => reject(new TypeError("Failed to fetch"));
      request.send(form);
    },
  );
  return unwrap(call);
}

// unwrap turns an error answer that isn't the API's JSON body, e.g. nginx's 413 page,
// into an `http_error`.
function parseErrorBody(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}
