import { expect, test, vi } from "vitest";

import { ApiError, NetworkError } from "../../api/client";

import { fakeApi } from "../../api/fakeApi";
import {
  getDatasetStats,
  listDatasets,
  uploadDataset,
  type ColumnMapping,
  type DatasetOut,
} from "./api";

const aDataset = (id: number): DatasetOut => ({
  id,
  project_id: 3,
  name: `dataset_${id}`,
  uploaded_by: { user_id: 1, full_name: "Omri" },
  created_at: "2026-12-05T10:00:00Z",
  report: {
    authors_read: 10,
    authors_kept: 10,
    posts_read: 100,
    posts_kept: 100,
    rejected_authors: {},
    rejected_posts: {},
    population_counts: null,
    authors_without_population: null,
  },
});

test("listDatasets reads every page of the project's datasets", async () => {
  const requests = fakeApi({
    "GET /api/projects/3/datasets": (request) => {
      const page = Number(new URL(request.url).searchParams.get("page"));
      const items = page === 1 ? [aDataset(1), aDataset(2)] : [aDataset(3)];
      return { status: 200, body: { items, total: 3, page, page_size: 100 } };
    },
  });

  const datasets = await listDatasets(3);

  expect(datasets.map((dataset) => dataset.id)).toEqual([1, 2, 3]);
  expect(requests.map((request) => new URL(request.url).search)).toEqual([
    "?page=1&page_size=100",
    "?page=2&page_size=100",
  ]);
});

const mapping: ColumnMapping = {
  authors: { author_id: "id", username: null, population: "country", metadata_columns: [] },
  posts: {
    post_id: "post_id",
    author_id: "id",
    text: "text",
    created_at: "created_utc",
    lang: null,
    metadata_columns: ["score"],
  },
};
const authorsFile = new File(["id,country\n"], "authors.csv", { type: "text/csv" });
const postsFile = new File(["post_id,id,text,created_utc,score\n"], "posts.csv");
const upload = { name: "pandora_v1", authorsFile, postsFile, mapping };

/** Stands in for the browser's XMLHttpRequest; the test answers it by hand. */
class FakeRequest {
  static last: FakeRequest;
  method = "";
  url = "";
  withCredentials = false;
  body: FormData | null = null;
  status = 0;
  responseText = "";
  upload: {
    onprogress:
      ((event: { lengthComputable: boolean; loaded: number; total: number }) => void) | null;
    onload: (() => void) | null;
  } = { onprogress: null, onload: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  ontimeout: (() => void) | null = null;

  constructor() {
    FakeRequest.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  send(body: FormData) {
    this.body = body;
  }
  answer(status: number, body: string) {
    this.status = status;
    this.responseText = body;
    this.onload?.();
  }
}

// Each test file has its own globals, so this reaches only the upload tests below.
vi.stubGlobal("XMLHttpRequest", FakeRequest);

test("uploadDataset sends the name, both files and the mapping as one form, with the cookie", async () => {
  const uploading = uploadDataset(3, upload);
  const request = FakeRequest.last;
  request.answer(201, JSON.stringify(aDataset(4)));

  expect((await uploading).id).toBe(4);
  expect(request.method).toBe("POST");
  expect(new URL(request.url).pathname).toBe("/api/projects/3/datasets");
  expect(request.withCredentials).toBe(true);
  expect(request.body?.get("name")).toBe("pandora_v1");
  expect((request.body?.get("authors_file") as File).name).toBe("authors.csv");
  expect((request.body?.get("posts_file") as File).name).toBe("posts.csv");
  expect(request.body?.get("mapping")).toBe(JSON.stringify(mapping));
});

test("uploadDataset reports the share sent so far, and 1 once everything is sent", () => {
  const onProgress = vi.fn();
  void uploadDataset(3, upload, onProgress);

  FakeRequest.last.upload.onprogress?.({ lengthComputable: true, loaded: 450, total: 1000 });
  // Without a known size there is no percent to show.
  FakeRequest.last.upload.onprogress?.({ lengthComputable: false, loaded: 600, total: 0 });
  // Sent in full: known even when the size never was.
  FakeRequest.last.upload.onload?.();

  expect(onProgress.mock.calls).toEqual([[0.45], [1]]);
});

test("an error answer becomes an ApiError with the API's code and message", async () => {
  const uploading = uploadDataset(3, upload);
  FakeRequest.last.answer(
    409,
    JSON.stringify({ code: "dataset_name_taken", message: "This project already has it." }),
  );

  await expect(uploading).rejects.toMatchObject({ status: 409, code: "dataset_name_taken" });
  await expect(uploading).rejects.toBeInstanceOf(ApiError);
});

test("an upload that gets no answer is a NetworkError", async () => {
  const uploading = uploadDataset(3, upload);
  FakeRequest.last.onerror?.();

  await expect(uploading).rejects.toBeInstanceOf(NetworkError);
});

test("an aborted upload is a NetworkError too, so it never hangs", async () => {
  const uploading = uploadDataset(3, upload);
  FakeRequest.last.onabort?.();

  await expect(uploading).rejects.toBeInstanceOf(NetworkError);
});

test("a success that isn't JSON fails instead of returning nothing", async () => {
  const uploading = uploadDataset(3, upload);
  FakeRequest.last.answer(200, "<html>Welcome</html>");

  await expect(uploading).rejects.toBeInstanceOf(SyntaxError);
});

test("getDatasetStats reads the stats of one dataset of the project", async () => {
  const stats = { period: "month", posts_over_time: [], posts_per_author: [] };
  const requests = fakeApi({
    "GET /api/projects/3/datasets/9/stats": () => ({ status: 200, body: stats }),
  });

  expect(await getDatasetStats(3, 9)).toEqual(stats);
  expect(requests).toHaveLength(1);
});
