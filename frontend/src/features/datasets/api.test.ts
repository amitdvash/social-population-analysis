import { expect, test } from "vitest";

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

test("uploadDataset sends the name, both files and the mapping as one form", async () => {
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
  const requests = fakeApi({ "POST /api/projects/3/datasets": { status: 201, body: aDataset(4) } });

  const dataset = await uploadDataset(3, { name: "pandora_v1", authorsFile, postsFile, mapping });

  expect(dataset.id).toBe(4);
  // Read as text: jsdom's File isn't the File that Node's Request.formData() expects, and
  // its name and contents don't survive into Node's Request, so only the fields are checked.
  const body = await requests[0].text();
  expect(requests[0].headers.get("content-type")).toMatch(/^multipart\/form-data; boundary=/);
  expect(body).toContain('name="name"\r\n\r\npandora_v1\r\n');
  expect(body).toContain('name="authors_file"; filename=');
  expect(body).toContain('name="posts_file"; filename=');
  expect(body).toContain(`name="mapping"\r\n\r\n${JSON.stringify(mapping)}\r\n`);
});

test("getDatasetStats reads the stats of one dataset of the project", async () => {
  const stats = { period: "month", posts_over_time: [], posts_per_author: [] };
  const requests = fakeApi({
    "GET /api/projects/3/datasets/9/stats": () => ({ status: 200, body: stats }),
  });

  expect(await getDatasetStats(3, 9)).toEqual(stats);
  expect(requests).toHaveLength(1);
});
