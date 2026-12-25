import { stopRun } from "./runs";
import { useRunAction } from "./useRunAction";

/** Stops a queued or running run, to resume later, and reloads what is on screen. */
export function useStopRun(projectId: number) {
  const { perform, error, isPending } = useRunAction(projectId, stopRun);
  return { stop: perform, error, isStopping: isPending };
}
