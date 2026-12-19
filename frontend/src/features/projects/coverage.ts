import { isActive, runDatasetId, type Run } from "../../shared/runs";
import type { Analysis } from "./analyses";

/**
 * The run a coverage cell shows for one analysis of one dataset: the newest active run, else
 * the newest succeeded one, else the newest failed or interrupted one; null when it never ran.
 * Cancelled runs don't count. `runs` is newest first, as the API gives them.
 */
export function coverageRun(runs: Run[], analysis: Analysis, datasetId: number): Run | null {
  const ofCell = runs.filter(
    (run) => run.type === analysis.jobType && runDatasetId(run) === datasetId,
  );
  return (
    ofCell.find(isActive) ??
    ofCell.find((run) => run.status === "succeeded") ??
    ofCell.find((run) => run.status === "failed" || run.status === "interrupted") ??
    null
  );
}
