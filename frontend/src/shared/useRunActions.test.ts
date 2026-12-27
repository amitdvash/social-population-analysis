import { describe, expect, test } from "vitest";

import type { Run } from "./runs";
import { runActionsWidth } from "./useRunActions";

const NOW = new Date("2026-12-27T12:00:00Z");

const aRun = (overrides: Partial<Run>): Run => ({
  id: 1,
  project_id: 1,
  type: "emotions",
  title: "Emotions · covid_healthcare_workers",
  params: { dataset_id: 2 },
  status: "succeeded",
  progress: { done: 10, total: 10 },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-12-27T09:00:00Z",
  queued_at: "2026-12-27T09:00:00Z",
  started_at: "2026-12-27T09:01:00Z",
  finished_at: "2026-12-27T11:00:00Z",
  ...overrides,
});

const succeeded = aRun({});
const running = aRun({ status: "running", finished_at: null });
const failed = aRun({ status: "failed" });
const queuedOverAnHour = aRun({
  status: "queued",
  queued_at: "2026-12-27T10:00:00Z",
  started_at: null,
  finished_at: null,
});

describe("runActionsWidth", () => {
  test("is narrow when no run shows a button", () => {
    expect(runActionsWidth([], NOW)).toBe(50);
    expect(runActionsWidth([succeeded, aRun({ status: "cancelled" })], NOW)).toBe(50);
  });

  test("fits Resume alone", () => {
    expect(runActionsWidth([succeeded, failed], NOW)).toBe(105);
  });

  test("fits Stop and Cancel on an active run", () => {
    expect(runActionsWidth([succeeded, failed, running], NOW)).toBe(147);
  });

  test("fits all three buttons on a run queued for over an hour", () => {
    expect(runActionsWidth([running, queuedOverAnHour], NOW)).toBe(224);
  });
});
