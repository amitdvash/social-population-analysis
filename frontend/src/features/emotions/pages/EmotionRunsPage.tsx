import Button from "@mui/material/Button";
import { useState } from "react";
import { Link } from "react-router";

import { Callout, EmptyState, PageHeader } from "../../../design-system";
import { AnalysisRunsTable } from "../../../shared/AnalysisRunsTable";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { useNotReadyReason } from "../../../shared/features";
import { Loaded } from "../../../shared/Loaded";
import { NotReadyCallout } from "../../../shared/NotReadyCallout";
import { isActive, REFRESH_MS, type Run } from "../../../shared/runs";
import { datasetLabel, describeRunScope } from "../../../shared/runScope";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listEmotionRuns, runDatasetId } from "../api";
import { RunEmotionsDialog } from "../components/RunEmotionsDialog";

/**
 * The project's emotions runs; a finished one opens its scores, any other its progress. Stop
 * keeps a run to resume later, Cancel ends it for good.
 */
export function EmotionRunsPage() {
  const projectId = useProjectId();
  const runs = useLoad(["emotionRuns", projectId], () => listEmotionRuns(projectId), {
    refreshAfter: (loaded) => (loaded.some(isActive) ? REFRESH_MS : false),
  });
  const datasets = useLoad(["datasets", projectId], () => listDatasets(projectId));
  const datasetList = datasets.load.state === "done" ? datasets.load.data : [];
  const [isRunDialogOpen, setIsRunDialogOpen] = useState(false);

  const datasetOf = (run: Run): DatasetOut | undefined =>
    datasetList.find((candidate) => candidate.id === runDatasetId(run));
  const datasetName = (run: Run) => datasetLabel(datasetOf(run), runDatasetId(run));
  const notReady = useNotReadyReason("emotions");
  // Disabled until the datasets load, while the project has none to run on, and while the
  // feature is not ready (e.g. its models are still downloading).
  const runButton = (
    <Button
      variant="contained"
      disabled={datasetList.length === 0 || notReady !== null}
      onClick={() => setIsRunDialogOpen(true)}
    >
      Run emotion analysis
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Emotions"
        description="Emotion and sentiment runs on this project's datasets. Open a finished run to see its scores."
        action={runButton}
      />
      <Callout>Scores are research estimates of what a text expresses, never a diagnosis.</Callout>
      {notReady && <NotReadyCallout reason={notReady} />}
      <Loaded load={runs.load} onRetry={runs.retry} errorMessage="The emotion runs didn't load.">
        {(loadedRuns) =>
          loadedRuns.length === 0 ? (
            <Loaded
              load={datasets.load}
              onRetry={datasets.retry}
              errorMessage="The datasets didn't load."
            >
              {(loadedDatasets) =>
                loadedDatasets.length === 0 ? (
                  <EmptyState
                    title="No datasets yet"
                    description="Upload a dataset to this project, then run emotion analysis on it."
                    action={
                      <Button
                        variant="contained"
                        component={Link}
                        to={`/projects/${projectId}/datasets/upload`}
                      >
                        Upload dataset
                      </Button>
                    }
                  />
                ) : (
                  <EmptyState
                    title="No emotion runs yet"
                    description="Run emotion analysis on one of this project's datasets. It runs in the background on the server."
                    action={runButton}
                  />
                )
              }
            </Loaded>
          ) : (
            <AnalysisRunsTable
              projectId={projectId}
              feature="emotions"
              runs={loadedRuns}
              nameHeader="Dataset and scope"
              nameOf={(run) => [datasetName(run)]}
              // Without its dataset (gone, or not loaded yet) a choice reads by population name,
              // and the authors without one as "No population".
              scopeOf={(run) =>
                describeRunScope(run.params, datasetOf(run)?.report.population_counts !== null)
              }
              datasetOf={datasetOf}
              searchPlaceholder="Run number or dataset"
              searchAdvice="Search by run number, like 12 or #12, or by part of a dataset's name."
              warning={
                datasets.load.state === "error" && (
                  <Callout tone="warning">
                    The datasets didn't load, so the runs show no dataset names or author counts.{" "}
                    <Button variant="text" onClick={datasets.retry}>
                      Try again
                    </Button>
                  </Callout>
                )
              }
            />
          )
        }
      </Loaded>
      {isRunDialogOpen && (
        <RunEmotionsDialog
          projectId={projectId}
          datasets={datasetList}
          onClose={() => setIsRunDialogOpen(false)}
        />
      )}
    </>
  );
}
