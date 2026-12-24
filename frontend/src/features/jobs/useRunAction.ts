import { useState } from "react";

import { messageOf } from "../../shared/apiErrors";
import { useReloadAfterChange } from "../../shared/useLoad";
import type { Run } from "./api";

/**
 * Runs a request that changes a run, then reloads what is on screen. `error` says in words
 * why it did not work, and `isPending` is true until then, so the button can wait.
 */
export function useRunAction(
  projectId: number,
  request: (projectId: number, runId: number) => Promise<Run>,
) {
  const reloadAfterChange = useReloadAfterChange();
  const [error, setError] = useState("");
  const [isPending, setIsPending] = useState(false);

  async function perform(run: Run) {
    setError("");
    setIsPending(true);
    try {
      await request(projectId, run.id);
    } catch (caught) {
      setError(messageOf(caught, "Something went wrong. Check your connection and try again."));
    } finally {
      // Also after an error: the run may have changed meanwhile (a 503 leaves it failed
      // again, a 409 means it just finished), and the screen shows that.
      await reloadAfterChange();
      setIsPending(false);
    }
  }

  return { perform, error, isPending };
}
