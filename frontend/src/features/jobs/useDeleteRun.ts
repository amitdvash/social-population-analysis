import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { ApiError } from "../../api/client";
import { useToast } from "../../design-system";
import { messageOf } from "../../shared/apiErrors";
import { runTitle, type Run } from "../../shared/runs";
import { useReloadAfterChange } from "../../shared/useLoad";
import { deleteRun } from "./api";

/**
 * Deletes the run its page shows, then opens the Runs list, also when the run was already
 * deleted, e.g. in another tab. `error` says in words why it did not work.
 */
export function useDeleteRun(run: Run) {
  const { id: runId, project_id: projectId } = run;
  const queryClient = useQueryClient();
  const reloadAfterChange = useReloadAfterChange();
  const navigate = useNavigate();
  const showToast = useToast();
  const [error, setError] = useState("");
  const isDeleted = useRef(false);

  // Only once the page has closed: until then it would load the deleted run again, and show
  // that it doesn't exist.
  useEffect(
    () => () => {
      if (isDeleted.current) queryClient.removeQueries({ queryKey: ["run", projectId, runId] });
    },
    [queryClient, projectId, runId],
  );

  async function remove() {
    setError("");
    let wasAlreadyDeleted = false;
    try {
      await deleteRun(projectId, runId);
    } catch (caught) {
      wasAlreadyDeleted = caught instanceof ApiError && caught.code === "job_not_found";
      if (!wasAlreadyDeleted) {
        setError(messageOf(caught, "Something went wrong. Check your connection and try again."));
        // The run may have changed meanwhile, e.g. another member resumed it.
        await reloadAfterChange();
        return;
      }
    }
    isDeleted.current = true;
    // Every list that may hold the run loads again, instead of first showing it from the cache.
    queryClient.removeQueries({ type: "inactive" });
    showToast(
      wasAlreadyDeleted
        ? { tone: "info", message: `${runTitle(run)} was already deleted.` }
        : { tone: "success", message: `${runTitle(run)} was deleted.` },
    );
    // Replaces the page, so Back does not return to the deleted run.
    await navigate(`/projects/${projectId}/runs`, { replace: true });
  }

  return { remove, error };
}
