import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

import {
  Callout,
  CellBox,
  DataTable,
  EmptyState,
  PageHeader,
  ProgressBar,
  StrongCell,
} from "../../../design-system";
import { Loaded } from "../../../shared/Loaded";
import { isActive, REFRESH_MS } from "../../../shared/runs";
import { RunStatusBadge } from "../../../shared/RunStatusBadge";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listRuns, type Run } from "../api";
import { CancelRunDialog } from "../components/CancelRunDialog";
import { canResume, describeProgress, percentDone, runTitle } from "../run";
import { useCancelRun } from "../useCancelRun";
import { useResumeRun } from "../useResumeRun";

// Fits the progress bar and the Resume button.
const ROW_HEIGHT = 53;

/**
 * The dialog follows the run as the list refreshes: its wording tracks the run's status, and
 * it closes once the run is no longer queued or running, since there is nothing left to cancel.
 */
function CancelDialogForRun({
  run,
  onConfirm,
  onClose,
}: {
  run: Run | undefined;
  onConfirm: (run: Run) => Promise<void>;
  onClose: () => void;
}) {
  const cancellable = run && isActive(run) ? run : null;
  useEffect(() => {
    if (run && !cancellable) onClose();
  }, [run, cancellable, onClose]);
  return <CancelRunDialog run={cancellable} onConfirm={onConfirm} onClose={onClose} />;
}

/** Every run in the project, with its progress; resume a failed, interrupted or stopped one, cancel a queued or running one. */
export function RunsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const { load, retry } = useLoad(["runs", projectId], () => listRuns(projectId), {
    refreshAfter: (runs) => (runs.some(isActive) ? REFRESH_MS : false),
  });
  const { resume, error: resumeError, isResuming } = useResumeRun(projectId);
  const { cancel, error: cancelError, isCancelling } = useCancelRun(projectId);
  const [runIdToCancel, setRunIdToCancel] = useState<number | null>(null);

  const columns: GridColDef<Run>[] = [
    {
      field: "type",
      headerName: "Run",
      flex: 1,
      minWidth: 200,
      valueGetter: (_value, row) => runTitle(row),
      renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
    },
    {
      field: "status",
      headerName: "Status",
      width: 160,
      renderCell: ({ row }) => (
        <CellBox>
          <RunStatusBadge status={row.status} />
        </CellBox>
      ),
    },
    {
      field: "progress",
      headerName: "Progress",
      width: 220,
      sortable: false,
      renderCell: ({ row }) => (
        <CellBox>
          <ProgressBar
            value={percentDone(row)}
            label={`${runTitle(row)} progress`}
            caption={describeProgress(row)}
          />
        </CellBox>
      ),
    },
    {
      field: "requested_by",
      headerName: "Started by",
      width: 160,
      valueGetter: (_value, row) => row.requested_by.full_name,
    },
    {
      field: "actions",
      headerName: "",
      width: 200,
      sortable: false,
      align: "right",
      // The buttons stop their click from reaching the row, which opens the run.
      renderCell: ({ row }) => (
        <CellBox>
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
        </CellBox>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Runs"
        description="Every analysis runs in the background on the server. You can close the page; the run continues."
      />
      <Callout>
        Each person can have up to 2 active runs. When the server's workers are all busy, a new run
        waits in line and shows as Queued until one is free.
      </Callout>
      {resumeError && <Callout tone="warning">{resumeError}</Callout>}
      {cancelError && <Callout tone="warning">{cancelError}</Callout>}
      <Loaded load={load} onRetry={retry} errorMessage="The runs didn't load.">
        {(runs) =>
          runs.length === 0 ? (
            <EmptyState
              title="No runs yet"
              description="Runs started from Questionnaires, Emotions or Topics appear here."
            />
          ) : (
            <>
              <DataTable
                rows={runs}
                columns={columns}
                rowHeight={ROW_HEIGHT}
                onRowClick={({ row }) => navigate(String(row.id))}
              />
              <CancelDialogForRun
                run={runs.find((run) => run.id === runIdToCancel)}
                onConfirm={cancel}
                onClose={() => setRunIdToCancel(null)}
              />
            </>
          )
        }
      </Loaded>
    </>
  );
}
