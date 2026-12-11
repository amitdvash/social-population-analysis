import type { Status } from "../../design-system";
import type { Run } from "./api";

/** How often an open run page or list asks the server again while a run is active. */
export const REFRESH_MS = 5000;

export const isActive = (run: Run) => run.status === "queued" || run.status === "running";

// The backend's RESUMABLE_QUEUED_AFTER (jobs/constants.py): a run queued this long was most
// likely never put on the queue.
const RESUMABLE_QUEUED_AFTER_MS = 3600_000;

/**
 * Failed and interrupted runs continue from their last finished batch, and so does a run
 * that has waited in the queue for over an hour.
 */
export function canResume(run: Run, now = new Date()): boolean {
  if (run.status === "queued") {
    return now.getTime() - new Date(run.queued_at).getTime() > RESUMABLE_QUEUED_AFTER_MS;
  }
  return run.status === "failed" || run.status === "interrupted";
}

/** "emotion_analysis" -> "Emotion analysis". */
export function humanize(name: string): string {
  const words = name.replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** "Questionnaire · run #14"; the API has no run name, so any job type reads the same way. */
export const runTitle = (run: Run) => `${humanize(run.type)} · run #${run.id}`;

/**
 * The badge for a run: an interrupted run has the failed style with its own label, and a
 * cancelled one the neutral queued style, since the kit has no cancelled state.
 */
export function badgeFor(status: Run["status"]): { status: Status; label?: string } {
  if (status === "succeeded") return { status: "done" };
  if (status === "interrupted") return { status: "failed", label: "Interrupted" };
  if (status === "cancelled") return { status: "queued", label: "Cancelled" };
  return { status };
}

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

/** "1 h 48 min", "25 min". */
export function formatMinutes(ms: number): string {
  const minutes = Math.round(ms / 60_000);
  const hours = Math.floor(minutes / 60);
  return hours === 0 ? `${minutes} min` : `${hours} h ${minutes % 60} min`;
}

/** From the start to the finish, or to `now` for a run still going; null before it starts. */
export function runningFor(run: Run, now: Date): number | null {
  if (run.started_at === null) return null;
  const end = run.finished_at === null ? now.getTime() : new Date(run.finished_at).getTime();
  return Math.max(0, end - new Date(run.started_at).getTime());
}

/**
 * Time left, if every remaining batch takes as long as the finished ones did on average.
 * Only for a running run on its first attempt with a finished batch and a known total;
 * otherwise null. After a resume, `done` includes batches of earlier attempts that
 * `started_at` does not cover, so the rate would be wrong.
 */
export function timeLeft(run: Run, now: Date): number | null {
  const { done, total } = run.progress;
  const elapsed = runningFor(run, now);
  if (
    run.status !== "running" ||
    run.attempt !== 1 ||
    elapsed === null ||
    done < 1 ||
    total === null
  )
    return null;
  return Math.max(0, (elapsed / done) * (total - done));
}

/** A value of the run's parameters as the page shows it. */
export function formatParam(value: unknown): string {
  if (value === null || value === undefined) return "-";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}
