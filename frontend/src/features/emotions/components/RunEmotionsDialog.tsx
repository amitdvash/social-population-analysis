import MuiLink from "@mui/material/Link";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { ApiError } from "../../../api/client";
import { Callout, FormDialog, SelectField } from "../../../design-system";
import type { DatasetOut } from "../../../shared/datasets";
import { formatCount } from "../../../shared/format";
import { useReloadAfterChange } from "../../../shared/useLoad";
import { startEmotionRun } from "../api";

const RUN_ERRORS: Record<string, string> = {
  active_job_limit_reached:
    "Too many runs are active in this project. Wait for one to finish on Runs, then try again.",
  queue_unavailable: "The server can't take a new run right now. Try again in a few minutes.",
  dataset_not_found:
    "This dataset is no longer in the project. Close this dialog and choose another.",
};

/** The run a `same_run_active` refusal names, which is still going. */
function sameActiveRunId(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.code !== "same_run_active") return null;
  const { details } = error;
  return typeof details === "object" &&
    details !== null &&
    "run_id" in details &&
    typeof details.run_id === "number"
    ? details.run_id
    : null;
}

function runErrorMessage(error: unknown): string {
  return (
    (error instanceof ApiError && RUN_ERRORS[error.code]) ||
    "The run wasn't started. Check your connection and try again."
  );
}

type RunEmotionsDialogProps = {
  projectId: number;
  datasets: DatasetOut[];
  onClose: () => void;
};

/** Starts emotion analysis on a dataset the researcher chooses, then opens the new run. */
export function RunEmotionsDialog({ projectId, datasets, onClose }: RunEmotionsDialogProps) {
  const navigate = useNavigate();
  const reloadAfterChange = useReloadAfterChange();
  const [datasetId, setDatasetId] = useState("");
  const [runError, setRunError] = useState("");
  const [sameRunId, setSameRunId] = useState<number | null>(null);

  async function startRun() {
    try {
      const started = await startEmotionRun(projectId, Number(datasetId));
      navigate(`/projects/${projectId}/runs/${started.id}`);
      // The run page and the menu's count need fresh data; this page is already left.
      void reloadAfterChange();
    } catch (error) {
      const activeRunId = sameActiveRunId(error);
      setRunError(activeRunId === null ? runErrorMessage(error) : "");
      setSameRunId(activeRunId);
    }
  }

  return (
    <FormDialog
      open
      title="Run emotion analysis"
      description="Scores every post with a sentiment model and an emotion model, then averages the scores per author and per population. It runs in the background."
      confirmLabel="Start run"
      confirmDisabled={datasetId === ""}
      onConfirm={startRun}
      onCancel={onClose}
    >
      <SelectField
        label="Dataset"
        placeholder="Choose a dataset"
        value={datasetId}
        onChange={(value) => {
          setDatasetId(value);
          setRunError("");
          setSameRunId(null);
        }}
        error={runError}
        options={datasets.map((candidate) => ({
          value: String(candidate.id),
          label: `${candidate.name} · ${formatCount(candidate.report.posts_kept)} posts`,
        }))}
      />
      {sameRunId !== null && (
        <Callout tone="warning">
          The same emotion analysis is already queued or running on this dataset. Open it to follow
          it, or cancel it to start again.{" "}
          <MuiLink component={Link} to={`/projects/${projectId}/runs/${sameRunId}`} color="inherit">
            Open run #{sameRunId}
          </MuiLink>
        </Callout>
      )}
      <Callout tone="success">
        Runs on the university server. Posts do not leave the server, and there is no cost.
      </Callout>
    </FormDialog>
  );
}
