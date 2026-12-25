import { cancelRun } from "./runs";
import { useRunAction } from "./useRunAction";

/** Cancels a queued or running run and reloads what is on screen; see `useRunAction`. */
export function useCancelRun(projectId: number) {
  const { perform, error, isPending } = useRunAction(projectId, cancelRun);
  return { cancel: perform, error, isCancelling: isPending };
}
