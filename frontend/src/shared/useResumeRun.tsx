import { useState } from "react";

import { ResumeRunDialog } from "./ResumeRunDialog";
import {
  listResumeOptions,
  resumeRun,
  type ResumeChoice,
  type ResumeOption,
  type Run,
} from "./runs";
import { useRunAction } from "./useRunAction";

/** Whether there is nothing to ask: no provider to choose, nobody's account, no posts sent out. */
function resumesAtOnce(options: ResumeOption[]): boolean {
  if (options.length === 0) return true;
  const [option] = options;
  return (
    options.length === 1 &&
    option.is_current &&
    option.unavailable_code === null &&
    !option.needs_own_key &&
    !option.sends_posts_out
  );
}

/**
 * Resumes a run and reloads what is on screen; see `useRunAction`. A run on an outside provider
 * first asks which one to go on with, in `resumeDialog`, which the screen shows.
 */
export function useResumeRun(projectId: number) {
  const [asking, setAsking] = useState<{ run: Run; options: ResumeOption[] } | null>(null);
  const { perform, error, isPending } = useRunAction(
    projectId,
    async (_projectId, runId, run: Run, choice?: ResumeChoice) => {
      if (choice) return resumeRun(projectId, runId, choice);
      const options = await listResumeOptions(projectId, runId);
      if (resumesAtOnce(options)) return resumeRun(projectId, runId);
      setAsking({ run, options });
    },
  );

  return {
    resume: (run: Run) => perform(run, run),
    error,
    isResuming: isPending,
    resumeDialog: asking && (
      <ResumeRunDialog
        run={asking.run}
        options={asking.options}
        onConfirm={(choice) => perform(asking.run, asking.run, choice)}
        onClose={() => setAsking(null)}
      />
    ),
  };
}
