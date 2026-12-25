import type { Weighting } from "../api";
import { weightingLabel } from "../scores";

/** The line under a figure's legend: said whenever each post counts once, never left out. */
export function weightingSubtitle(weighting: Weighting): string | null {
  return weighting === "post"
    ? "Each post counts once: a population's score is the mean of its posts."
    : null;
}

type RunDetails = {
  /** e.g. "Run #12 · covid_healthcare_workers". */
  run: string;
  /** e.g. "Emotions". */
  view: string;
  /** e.g. "Monthly periods, UTC, weeks from Monday"; null for scores over the whole run. */
  periods: string | null;
  /** e.g. "1 Jan 2025 – 18 Nov 2026". */
  range: string;
  weighting: Weighting;
  aggregationVersion: string;
};

/** The run, its data and its rules, in one line, so a figure can be traced to its numbers. */
export function detailsLine(details: RunDetails): string {
  return [
    details.run,
    details.view,
    ...(details.periods ? [details.periods] : []),
    details.range,
    `${weightingLabel(details.weighting)} (aggregation version ${details.aggregationVersion})`,
    "Research estimates, not a diagnosis.",
  ].join(" · ");
}
