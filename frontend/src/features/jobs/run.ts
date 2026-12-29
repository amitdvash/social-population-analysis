import { formatDateTime } from "../../shared/format";
import { humanize, type RunDetail } from "../../shared/runs";

/** "1 h 48 min", "25 min". */
export function formatMinutes(ms: number): string {
  const minutes = Math.round(ms / 60_000);
  const hours = Math.floor(minutes / 60);
  return hours === 0 ? `${minutes} min` : `${hours} h ${minutes % 60} min`;
}

/**
 * Time left, if every remaining batch takes as long as the current attempt's batches did on
 * average, without the time it took to skip the saved ones. Null while that rate is unknown:
 * the run is not running, its attempt has not finished a batch of its own yet, or the total or
 * where its own batches began is not known.
 */
export function timeLeft(run: RunDetail): number | null {
  const { done, total } = run.progress;
  const attempt = run.attempts.at(-1);
  if (
    run.status !== "running" ||
    total === null ||
    !attempt ||
    attempt.batches_at_start === null ||
    attempt.processing_seconds === null
  )
    return null;
  const doneInAttempt = done - attempt.batches_at_start;
  if (doneInAttempt < 1) return null;
  return Math.max(0, ((attempt.processing_seconds * 1000) / doneInAttempt) * (total - done));
}

/** Every start, resume and end of the run, oldest first, with the provider it asked from there. */
export function runHistory(run: RunDetail): { at: string; event: string }[] {
  return run.attempts.flatMap(({ attempt, started_at, ended_at, outcome, provider_label }) => {
    const events = [];
    if (started_at !== null) {
      const start = attempt === 1 ? "Started" : "Resumed";
      const event = provider_label === null ? start : `${start} on ${provider_label}`;
      events.push({ at: started_at, event });
    }
    if (ended_at !== null && outcome !== null) {
      let event = outcome === "succeeded" ? "Finished" : humanize(outcome);
      // Resumed after waiting in the queue for over an hour, so nothing was interrupted.
      if (started_at === null && outcome === "interrupted") event = "Did not start";
      events.push({ at: ended_at, event });
    }
    return events;
  });
}

/** A value of the run's parameters as the page shows it. */
export function formatParam(value: unknown): string {
  if (value === null || value === undefined) return "-";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

/**
 * A run's error with its times in the user's own time zone. The API writes them in UTC, as in
 * "after 28 Dec 2026, 20:26 UTC", because the message is saved when the run stops.
 */
export function withLocalTimes(message: string): string {
  return message.replace(/(\d{2} [A-Z][a-z]{2} \d{4}), (\d{2}:\d{2}) UTC/g, (_, day, time) =>
    formatDateTime(`${day} ${time} UTC`),
  );
}
