import { expect, test } from "vitest";

import type { Run } from "../../shared/runs";
import { coverageRun } from "./coverage";

const emotions = { jobType: "emotions", label: "Emotions", page: "emotions" };

const aRun = (id: number, status: Run["status"], overrides: Partial<Run> = {}): Run => ({
  id,
  project_id: 1,
  type: "emotions",
  params: { dataset_id: 2 },
  status,
  progress: { done: 1, total: 1 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-14T09:00:00Z",
  queued_at: "2026-12-14T09:00:00Z",
  started_at: "2026-12-14T09:01:00Z",
  finished_at: "2026-12-14T12:00:00Z",
  ...overrides,
});

test("an active run wins over newer finished ones", () => {
  const runs = [aRun(4, "failed"), aRun(3, "succeeded"), aRun(2, "running"), aRun(1, "queued")];

  expect(coverageRun(runs, emotions, 2)?.id).toBe(2);
});

test("without an active run, the newest succeeded one wins over a newer failure", () => {
  const runs = [aRun(3, "interrupted"), aRun(2, "succeeded"), aRun(1, "succeeded")];

  expect(coverageRun(runs, emotions, 2)?.id).toBe(2);
});

test("a failed or interrupted run shows when nothing succeeded, and cancelled runs never count", () => {
  expect(coverageRun([aRun(2, "cancelled"), aRun(1, "interrupted")], emotions, 2)?.id).toBe(1);
  expect(coverageRun([aRun(1, "cancelled")], emotions, 2)).toBeNull();
});

test("only runs of this analysis on this dataset count", () => {
  const runs = [
    aRun(2, "succeeded", { type: "topics" }),
    aRun(1, "succeeded", { params: { dataset_id: 3 } }),
  ];

  expect(coverageRun(runs, emotions, 2)).toBeNull();
});
