import { useState } from "react";
import { useNavigate } from "react-router";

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

  async function startRun() {
    try {
      const started = await startEmotionRun(projectId, Number(datasetId));
      navigate(`/projects/${projectId}/runs/${started.id}`);
      // The run page and the menu's count need fresh data; this page is already left.
      void reloadAfterChange();
    } catch (error) {
      setRunError(runErrorMessage(error));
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
        }}
        error={runError}
        options={datasets.map((candidate) => ({
          value: String(candidate.id),
          label: `${candidate.name} · ${formatCount(candidate.report.posts_kept)} posts`,
        }))}
      />
      <Callout tone="success">
        Runs on the university server. Posts do not leave the server, and there is no cost.
      </Callout>
    </FormDialog>
  );
}
