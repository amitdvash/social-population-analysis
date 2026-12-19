import { expect, test } from "vitest";

import { runDatasetId, type Run } from "./runs";

const run: Run = {
  id: 1,
  project_id: 1,
  type: "emotions",
  params: { dataset_id: 7 },
  status: "succeeded",
  progress: { done: 1, total: 1 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-05T09:00:00Z",
  queued_at: "2026-12-05T09:00:00Z",
  started_at: "2026-12-05T09:01:00Z",
  finished_at: "2026-12-05T09:30:00Z",
};

test("runDatasetId reads the dataset from the run's params", () => {
  expect(runDatasetId(run)).toBe(7);
  expect(runDatasetId({ ...run, params: {} })).toBeNull();
});
