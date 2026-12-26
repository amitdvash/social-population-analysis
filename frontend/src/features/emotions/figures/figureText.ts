import type { Resolution, Weighting } from "../api";

/** The line under a figure's legend: how a population's score was averaged, on every figure. */
export function weightingSubtitle(weighting: Weighting): string {
  return weighting === "post"
    ? "Each post counts once: a population's score is the mean of its posts."
    : "Each author counts once: a population's score is the mean of its authors' means.";
}

const PERIODS: Record<Resolution, string> = {
  day: "Daily periods, UTC.",
  week: "Weekly periods, UTC, weeks from Monday.",
  month: "Monthly periods, UTC.",
  year: "Yearly periods, UTC.",
};

/** How a figure's periods are cut; only weeks need the day they start on. */
export function periodsNote(resolution: Resolution): string {
  return PERIODS[resolution];
}

/** The note every figure ends with, as every score on screen says. */
export const ESTIMATES_NOTE = "Research estimates, not a diagnosis.";

type RunDetails = {
  /** e.g. "Run #12 · covid_healthcare_workers". */
  run: string;
  /** e.g. "Emotions". */
  view: string;
  aggregationVersion: string;
};

/** The run, its score view and its rules' version, so a figure can be traced to its numbers. */
export function detailsLine(details: RunDetails): string {
  return [details.run, details.view, `Aggregation version ${details.aggregationVersion}.`].join(
    " · ",
  );
}
