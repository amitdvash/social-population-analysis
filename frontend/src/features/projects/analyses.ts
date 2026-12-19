/** An analysis that runs in the background, as Overview's coverage table shows it. */
export type Analysis = {
  /** The `type` of its runs. */
  jobType: string;
  label: string;
  /** Its page under the project; it opens on a dataset given as `?dataset=<id>`. */
  page: string;
};

// Only analyses that run for real. Questionnaires join once their runs and screens are
// connected (#112).
export const ANALYSES: Analysis[] = [{ jobType: "emotions", label: "Emotions", page: "emotions" }];
