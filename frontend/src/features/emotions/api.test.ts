import { expect, test } from "vitest";

import { fakeApi } from "../../api/fakeApi";
import type { Run } from "../../shared/runs";
import {
  downloadUrl,
  getAuthorScores,
  getPopulationScores,
  getPopulationScoresOverTime,
  getPostDays,
  listEmotionRuns,
  overTimeDownloadUrl,
  runDatasetId,
  startEmotionRun,
} from "./api";

const aRun = (id: number, type: string, datasetId = 2): Run => ({
  id,
  project_id: 1,
  type,
  title: "Emotions · covid_tweets",
  params: { dataset_id: datasetId },
  status: "succeeded",
  progress: { done: 1, total: 1 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-05T09:00:00Z",
  queued_at: "2026-12-05T09:00:00Z",
  started_at: "2026-12-05T09:01:00Z",
  finished_at: "2026-12-05T09:30:00Z",
});

test("listEmotionRuns keeps the emotions runs in the order the API gives them, newest first", async () => {
  fakeApi({
    "GET /api/projects/1/jobs": {
      status: 200,
      body: {
        items: [aRun(14, "questionnaire"), aRun(13, "emotions"), aRun(9, "emotions")],
        total: 3,
        page: 1,
        page_size: 100,
      },
    },
  });

  const runs = await listEmotionRuns(1);

  expect(runs.map((run) => run.id)).toEqual([13, 9]);
});

test("runDatasetId reads the dataset from the run's params", () => {
  expect(runDatasetId(aRun(1, "emotions", 7))).toBe(7);
  expect(runDatasetId({ ...aRun(1, "emotions"), params: {} })).toBeNull();
});

test("startEmotionRun posts the dataset and its scope to the project's emotions runs", async () => {
  const requests = fakeApi({
    "POST /api/projects/1/emotions/runs": { status: 201, body: aRun(15, "emotions") },
  });
  const params = {
    dataset_id: 2,
    populations: [{ population: "Doctors", authors: 20 }],
    sample_seed: 7,
    post_filters: [{ kind: "languages" as const, languages: ["en"] }],
  };

  const run = await startEmotionRun(1, params);

  expect(run.id).toBe(15);
  expect(await requests[0].json()).toEqual(params);
});

test("getPopulationScores reads the run's populations with their weighting", async () => {
  const requests = fakeApi({
    "GET /api/projects/1/emotions/runs/13/populations": {
      status: 200,
      body: { aggregation_version: "1", provenance: {}, note: "n", items: [] },
    },
  });

  await getPopulationScores(1, 13, "post");

  expect(requests).toHaveLength(1);
  expect(new URL(requests[0].url).searchParams.get("weighting")).toBe("post");
});

test("getPostDays reads the run's first and last post day", async () => {
  const days = { first_post_day: "2025-01-03", last_post_day: "2026-11-18" };
  const requests = fakeApi({
    "GET /api/projects/1/emotions/runs/13/post-days": { status: 200, body: days },
  });

  expect(await getPostDays(1, 13)).toEqual(days);
  expect(requests).toHaveLength(1);
});

test("getAuthorScores asks for the page by its number from 1, 25 to a page", async () => {
  const requests = fakeApi({
    "GET /api/projects/1/emotions/runs/13/authors": {
      status: 200,
      body: {
        aggregation_version: "1",
        provenance: {},
        note: "n",
        items: [],
        total: 0,
        page: 2,
        page_size: 25,
      },
    },
  });

  await getAuthorScores(1, 13, 2, 25);

  const query = new URL(requests[0].url).searchParams;
  expect(query.get("page")).toBe("2");
  expect(query.get("page_size")).toBe("25");
});

test("a post download is the run's results, and the others are the emotions downloads", () => {
  const origin = window.location.origin;

  expect(downloadUrl(1, 13, "posts", "csv", "post")).toBe(
    `${origin}/api/projects/1/jobs/13/results?format=csv`,
  );
  expect(downloadUrl(1, 13, "authors", "xlsx", "post")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/authors/download?format=xlsx`,
  );
  expect(downloadUrl(1, 13, "populations", "csv", "post")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/populations/download?format=csv&weighting=post`,
  );
  expect(downloadUrl(1, 13, "populations", "xlsx", "author")).toBe(
    `${origin}/api/projects/1/emotions/runs/13/populations/download?format=xlsx&weighting=author`,
  );
});

test("getPopulationScoresOverTime asks for the resolution and only the dates it has", async () => {
  const body = { aggregation_version: "2", provenance: {}, note: "n", items: [] };
  const requests = fakeApi({
    "GET /api/projects/1/emotions/runs/13/populations/over-time": { status: 200, body },
  });

  await getPopulationScoresOverTime(1, 13, {
    resolution: "week",
    from: "2026-12-01",
    weighting: "post",
  });

  const query = new URL(requests[0].url).searchParams;
  expect(query.get("resolution")).toBe("week");
  expect(query.get("from")).toBe("2026-12-01");
  expect(query.has("to")).toBe(false);
  expect(query.get("weighting")).toBe("post");
});

test("the over-time download carries its format, resolution, dates and weighting", () => {
  const origin = window.location.origin;
  const path = `${origin}/api/projects/1/emotions/runs/13/populations/over-time/download`;

  expect(overTimeDownloadUrl(1, 13, { resolution: "month", weighting: "author" }, "csv")).toBe(
    `${path}?format=csv&resolution=month&weighting=author`,
  );
  expect(
    overTimeDownloadUrl(
      1,
      13,
      { resolution: "day", from: "2026-12-01", to: "2026-12-31", weighting: "post" },
      "xlsx",
    ),
  ).toBe(`${path}?format=xlsx&resolution=day&from=2026-12-01&to=2026-12-31&weighting=post`);
});
