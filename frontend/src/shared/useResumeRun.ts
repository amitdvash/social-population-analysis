import { resumeRun } from "./runs";
import { useRunAction } from "./useRunAction";

/** Resumes a run and reloads what is on screen; see `useRunAction`. */
export function useResumeRun(projectId: number) {
  const { perform, error, isPending } = useRunAction(projectId, resumeRun);
  return { resume: perform, error, isResuming: isPending };
}
