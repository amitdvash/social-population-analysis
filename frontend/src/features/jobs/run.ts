import type { Run } from "../../shared/runs";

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
