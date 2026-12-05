import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { useNavigate } from "react-router";

import {
  Callout,
  CellBox,
  DataTable,
  EmptyState,
  PageHeader,
  ProgressBar,
  StatusBadge,
  StrongCell,
} from "../../../design-system";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { cancelRun, listRuns, resumeRun, type Run } from "../api";
import { CancelRunDialog } from "../components/CancelRunDialog";

// Fits the progress bar and the Resume button.
const ROW_HEIGHT = 53;

/** Every run in the project, with its progress; cancel a running one or resume a failed one. */
export function RunsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const [version, setVersion] = useState(0);
  const { load, retry } = useLoad(() => listRuns(projectId), `${projectId}:${version}`);
  const [cancelling, setCancelling] = useState<Run | null>(null);

  const reload = () => setVersion((previous) => previous + 1);

  async function cancel() {
    if (!cancelling) return;
    await cancelRun(projectId, cancelling.id);
    setCancelling(null);
    reload();
  }

  async function resume(run: Run) {
    await resumeRun(projectId, run.id);
    reload();
  }

  const columns: GridColDef<Run>[] = [
    {
      field: "name",
      headerName: "Run",
      flex: 1,
      minWidth: 200,
      renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
    },
    { field: "dataset_name", headerName: "Dataset", width: 200 },
    {
      field: "status",
      headerName: "Status",
      width: 160,
      renderCell: ({ row }) => (
        <CellBox>
          <StatusBadge status={row.status} />
        </CellBox>
      ),
    },
    {
      field: "percent",
      headerName: "Progress",
      width: 220,
      renderCell: ({ row }) => (
        <CellBox>
          <ProgressBar
            value={row.percent}
            label={`${row.name} progress`}
            caption={row.progress_text}
          />
        </CellBox>
      ),
    },
    { field: "started_by", headerName: "Started by", width: 160 },
    {
      field: "actions",
      headerName: "",
      width: 110,
      sortable: false,
      align: "right",
      // The buttons stop their click from reaching the row, which opens the run.
      renderCell: ({ row }) => (
        <CellBox>
          {(row.status === "running" || row.status === "queued") && (
            <Button
              variant="text"
              onClick={(event) => {
                event.stopPropagation();
                setCancelling(row);
              }}
            >
              Cancel
            </Button>
          )}
          {row.status === "failed" && (
            <Button
              variant="outlined"
              onClick={(event) => {
                event.stopPropagation();
                void resume(row);
              }}
            >
              Resume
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
        Each person can have up to 2 active runs. A new run starts right away; when the server is
        busy, runs go slower instead of waiting in line.
      </Callout>
      <Loaded load={load} onRetry={retry} errorMessage="The runs didn't load.">
        {(runs) =>
          runs.length === 0 ? (
            <EmptyState
              title="No runs yet"
              description="Runs started from Questionnaires, Emotions or Topics appear here."
            />
          ) : (
            <DataTable
              rows={runs}
              columns={columns}
              rowHeight={ROW_HEIGHT}
              onRowClick={({ row }) => navigate(String(row.id))}
            />
          )
        }
      </Loaded>
      <CancelRunDialog
        runName={cancelling?.name ?? null}
        onConfirm={cancel}
        onClose={() => setCancelling(null)}
      />
    </>
  );
}
