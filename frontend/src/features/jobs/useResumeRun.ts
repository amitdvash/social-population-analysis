import { useState } from "react";

import { ApiError } from "../../api/client";
import { useReloadAfterChange } from "../../shared/useLoad";
import { resumeRun, type Run } from "./api";

// The backend words its errors for the user (active_job_limit_reached, job_not_resumable,
// queue_unavailable); an answer that did not come from the API itself gets a general line.
function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.code !== "http_error") return error.message;
  return "Something went wrong. Check your connection and try again.";
}

/** Resumes a run and reloads what is on screen; `error` says in words why it did not work. */
export function useResumeRun(projectId: number) {
  const reloadAfterChange = useReloadAfterChange();
  const [error, setError] = useState("");

  async function resume(run: Run) {
    setError("");
    try {
      await resumeRun(projectId, run.id);
    } catch (caught) {
      setError(errorMessage(caught));
      return;
    }
    await reloadAfterChange();
  }

  return { resume, error };
}
