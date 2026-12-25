import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import {
  Callout,
  CellBox,
  DataTable,
  EmptyState,
  PageHeader,
  ProgressBar,
  StrongCell,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { CancelDialogForRun } from "../../../shared/CancelRunDialog";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { formatCount, formatStarted } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import {
  canResume,
  describeProgress,
  isActive,
  percentDone,
  REFRESH_MS,
  type Run,
} from "../../../shared/runs";
import { RunStatusBadge } from "../../../shared/RunStatusBadge";
import { useCancelRun } from "../../../shared/useCancelRun";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { useResumeRun } from "../../../shared/useResumeRun";
import { useStopRun } from "../../../shared/useStopRun";
import { listEmotionRuns, runAuthorCount, runDatasetId } from "../api";
import { RunEmotionsDialog } from "../components/RunEmotionsDialog";

// Fits the progress bar and the Resume button, as on Runs.
const ROW_HEIGHT = 53;

/**
 * The project's emotions runs; a finished one opens its scores, any other its progress. Stop
 * keeps a run to resume later, Cancel ends it for good.
 */
export function EmotionRunsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const runs = useLoad(["emotionRuns", projectId], () => listEmotionRuns(projectId), {
    refreshAfter: (loaded) => (loaded.some(isActive) ? REFRESH_MS : false),
  });
  const datasets = useLoad(["datasets", projectId], () => listDatasets(projectId));
  const datasetList = datasets.load.state === "done" ? datasets.load.data : [];
  const { resume, error: resumeError, isResuming } = useResumeRun(projectId);
  const { cancel, error: cancelError, isCancelling } = useCancelRun(projectId);
  const { stop, error: stopError, isStopping } = useStopRun(projectId);
  const [runIdToCancel, setRunIdToCancel] = useState<number | null>(null);
  const [isRunDialogOpen, setIsRunDialogOpen] = useState(false);

  const datasetOf = (run: Run): DatasetOut | undefined =>
    datasetList.find((candidate) => candidate.id === runDatasetId(run));

  const columns: GridColDef<Run>[] = [
    {
      field: "id",
      headerName: "Run",
      width: 100,
      renderCell: ({ value }) => <StrongCell>#{value}</StrongCell>,
    },
    {
      field: "dataset",
      headerName: "Dataset",
      flex: 1,
      minWidth: 200,
      // A run keeps only the dataset's id, and the dataset may be gone by now.
      valueGetter: (_value, row) => datasetOf(row)?.name ?? `Dataset #${runDatasetId(row)}`,
    },
    {
      field: "authors",
      headerName: "Authors",
      width: 110,
      valueGetter: (_value, row) => {
        const dataset = datasetOf(row);
        return dataset ? runAuthorCount(row, dataset.report) : null;
      },
      valueFormatter: (value: number | null) => (value === null ? "—" : formatCount(value)),
    },
    {
      field: "status",
      headerName: "Status",
      width: 140,
      renderCell: ({ row }) => (
        <CellBox>
          <RunStatusBadge status={row.status} />
        </CellBox>
      ),
    },
    {
      field: "progress",
      headerName: "Progress",
      width: 200,
      sortable: false,
      renderCell: ({ row }) => (
        <CellBox>
          <ProgressBar
            value={percentDone(row)}
            label={`Run #${row.id} progress`}
            caption={describeProgress(row)}
          />
        </CellBox>
      ),
    },
    {
      field: "started_at",
      headerName: "Started",
      width: 130,
      valueFormatter: (value: Run["started_at"]) => (value === null ? "—" : formatStarted(value)),
    },
    {
      field: "actions",
      headerName: "",
      // Room for Resume, Stop and Cancel together, on a run queued for over an hour.
      width: 300,
      sortable: false,
      align: "right",
      // The buttons stop their click from reaching the row, which opens the run.
      renderCell: ({ row }) => (
        <CellBox>
          <Box sx={{ display: "flex", gap: tokens.space.sm }}>
            {canResume(row) && (
              <Button
                variant="outlined"
                disabled={isResuming}
                onClick={(event) => {
                  event.stopPropagation();
                  void resume(row);
                }}
              >
                Resume
              </Button>
            )}
            {isActive(row) && (
              <Button
                variant="outlined"
                disabled={isStopping}
                onClick={(event) => {
                  event.stopPropagation();
                  void stop(row);
                }}
              >
                Stop
              </Button>
            )}
            {isActive(row) && (
              <Button
                variant="text"
                disabled={isCancelling}
                onClick={(event) => {
                  event.stopPropagation();
                  setRunIdToCancel(row.id);
                }}
              >
                Cancel
              </Button>
            )}
          </Box>
        </CellBox>
      ),
    },
  ];

  // Disabled until the datasets load, and while the project has none to run on.
  const runButton = (
    <Button
      variant="contained"
      disabled={datasetList.length === 0}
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
      {resumeError && <Callout tone="warning">{resumeError}</Callout>}
      {cancelError && <Callout tone="warning">{cancelError}</Callout>}
      {stopError && <Callout tone="warning">{stopError}</Callout>}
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
            <Loaded
              load={datasets.load}
              onRetry={datasets.retry}
              errorMessage="The emotion runs didn't load."
            >
              {() => (
                <>
                  <DataTable
                    rows={loadedRuns}
                    columns={columns}
                    rowHeight={ROW_HEIGHT}
                    onRowClick={({ row }) =>
                      navigate(
                        row.status === "succeeded"
                          ? `/projects/${projectId}/emotions/${row.id}`
                          : `/projects/${projectId}/runs/${row.id}`,
                      )
                    }
                  />
                  <CancelDialogForRun
                    run={loadedRuns.find((run) => run.id === runIdToCancel)}
                    onConfirm={cancel}
                    onClose={() => setRunIdToCancel(null)}
                  />
                </>
              )}
            </Loaded>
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
