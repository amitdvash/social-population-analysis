import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";
import { fetchAllPages } from "./fetchAllPages";

export type RunStatus = components["schemas"]["JobStatus"];

/** One background run of an analysis, as the API's job. */
export type Run = components["schemas"]["JobOut"];

/**
 * One run in a list, with the authors and posts it recorded it reads when it started; null
 * before that, and for a run from before runs recorded them.
 */
export type ListedRun = components["schemas"]["JobListItemOut"];

/** One run with its attempts, the first run and every resume, oldest first. */
export type RunDetail = components["schemas"]["JobDetailOut"];

/** One provider a run may resume with; every one offers the model the run started with. */
export type ResumeOption = components["schemas"]["ResumeOptionOut"];

/** The provider and model a run resumes with, from its options. */
export type ResumeChoice = components["schemas"]["ResumeJobIn"];

/** How often an open run page or list asks the server again while a run is active. */
export const REFRESH_MS = 5000;

export const isActive = (run: Run) => run.status === "queued" || run.status === "running";

/** Every run in the project, newest first. */
export function listRuns(projectId: number): Promise<ListedRun[]> {
  return fetchAllPages((page, pageSize) =>
    unwrap(
      api.GET("/api/projects/{project_id}/jobs", {
        params: { path: { project_id: projectId }, query: { page, page_size: pageSize } },
      }),
    ),
  );
}

/** A 404 `job_not_found` for a run that is not in this project. */
export function getRun(projectId: number, runId: number): Promise<RunDetail> {
  return unwrap(
    api.GET("/api/projects/{project_id}/jobs/{job_id}", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}

/** What this user may resume the run with; empty for a run with nothing to choose. */
export function listResumeOptions(projectId: number, runId: number): Promise<ResumeOption[]> {
  return unwrap(
    api.GET("/api/projects/{project_id}/jobs/{job_id}/resume-options", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}

/**
 * Continues a failed, interrupted or stopped run from its last finished batch, with the choice
 * or else with what its last attempt used. A 409 such as `active_job_limit_reached`,
 * `job_not_resumable` or `llm_key_missing`, or a 503 `queue_unavailable`.
 */
export function resumeRun(projectId: number, runId: number, choice?: ResumeChoice): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/jobs/{job_id}/resume", {
      params: { path: { project_id: projectId, job_id: runId } },
      body: choice,
    }),
  );
}

/**
 * Ends a queued or running run for good. A 409 `job_not_cancellable` for a run that already
 * finished.
 */
export function cancelRun(projectId: number, runId: number): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/jobs/{job_id}/cancel", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}

/**
 * Stops a queued or running run after its current batch, so that Resume continues it later.
 * A 409 `job_not_stoppable` for a run that already finished.
 */
export function stopRun(projectId: number, runId: number): Promise<Run> {
  return unwrap(
    api.POST("/api/projects/{project_id}/jobs/{job_id}/stop", {
      params: { path: { project_id: projectId, job_id: runId } },
    }),
  );
}

// The backend's RESUMABLE_QUEUED_AFTER (jobs/constants.py): a run queued this long was most
// likely never put on the queue.
const RESUMABLE_QUEUED_AFTER_MS = 3600_000;

/**
 * Failed, interrupted and stopped runs continue from their last finished batch, and so does
 * a run that has waited in the queue for over an hour.
 */
export function canResume(run: Run, now = new Date()): boolean {
  if (run.status === "queued") {
    return now.getTime() - new Date(run.queued_at).getTime() > RESUMABLE_QUEUED_AFTER_MS;
  }
  return run.status === "failed" || run.status === "interrupted" || run.status === "stopped";
}

/** "emotion_analysis" -> "Emotion analysis". */
export function humanize(name: string): string {
  const words = name.replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Titles are not unique, so the number tells runs apart. */
export const runNumber = (run: Run) => `run #${run.id}`;

/** "PHQ-9 · covid_tweets · run #14". */
export const runTitle = (run: Run) => `${run.title} · ${runNumber(run)}`;

/** Whole percent of the run's batches finished; 0 while the total is not known. */
export function percentDone(run: Run): number {
  if (run.status === "succeeded") return 100;
  const { done, total } = run.progress;
  if (total === null || total === 0) return 0;
  return Math.min(100, Math.floor((done / total) * 100));
}

/** "12 / 42 batches", or "12 batches" while the total is not known. */
export function describeProgress(run: Run): string {
  const { done, total } = run.progress;
  return total === null ? `${done} batches` : `${done} / ${total} batches`;
}
