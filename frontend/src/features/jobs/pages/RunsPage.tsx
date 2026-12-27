import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useNavigate } from "react-router";

import {
  Callout,
  CellBox,
  DataTable,
  EmptyState,
  PageHeader,
  ProgressBar,
} from "../../../design-system";
import { Loaded } from "../../../shared/Loaded";
import { runActionsWidth, useRunActions } from "../../../shared/useRunActions";
import {
  describeProgress,
  isActive,
  listRuns,
  percentDone,
  REFRESH_MS,
  runNumber,
  runTitle,
  type Run,
} from "../../../shared/runs";
import { RunStatusBadge } from "../../../shared/RunStatusBadge";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";

// Fits two lines of a run's title and the line with its number.
const ROW_HEIGHT = 72;
const TITLE_LINES = 2;

/** The number has its own line, so cutting a long title never cuts it. */
function RunTitleCell({ run }: { run: Run }) {
  return (
    <Box
      title={runTitle(run)}
      sx={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%" }}
    >
      <Typography
        variant="bodyStrong"
        sx={{
          display: "-webkit-box",
          WebkitBoxOrient: "vertical",
          WebkitLineClamp: TITLE_LINES,
          overflow: "hidden",
          // DataGrid cells do not wrap, and a dataset name can be one long word.
          whiteSpace: "normal",
          overflowWrap: "anywhere",
        }}
      >
        {run.title}
      </Typography>
      <Typography variant="small" color="text.secondary">
        {runNumber(run)}
      </Typography>
    </Box>
  );
}

/**
 * Every run in the project, with its progress; resume a failed, interrupted or stopped one,
 * stop or cancel a queued or running one.
 */
export function RunsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const { load, retry } = useLoad(["runs", projectId], () => listRuns(projectId), {
    refreshAfter: (runs) => (runs.some(isActive) ? REFRESH_MS : false),
  });
  const { buttonsFor, feedback } = useRunActions(projectId);

  const columns: GridColDef<Run>[] = [
    {
      field: "type",
      headerName: "Run",
      flex: 1,
      minWidth: 200,
      valueGetter: (_value, row) => runTitle(row),
      renderCell: ({ row }) => <RunTitleCell run={row} />,
    },
    {
      field: "status",
      headerName: "Status",
      // Fits the longest label, "Interrupted".
      width: 128,
      renderCell: ({ row }) => (
        <CellBox>
          <RunStatusBadge status={row.status} />
        </CellBox>
      ),
    },
    {
      field: "progress",
      headerName: "Progress",
      width: 160,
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
      width: 130,
      valueGetter: (_value, row) => row.requested_by.full_name,
    },
    {
      field: "actions",
      headerName: "",
      width: runActionsWidth(load.state === "done" ? load.data : []),
      sortable: false,
      align: "right",
      renderCell: ({ row }) => <CellBox>{buttonsFor(row)}</CellBox>,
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
      <Loaded load={load} onRetry={retry} errorMessage="The runs didn't load.">
        {(runs) =>
          runs.length === 0 ? (
            <EmptyState
              title="No runs yet"
              description="Runs started from Questionnaires, Emotions or Topics appear here."
            />
          ) : (
            <>
              {feedback(runs)}
              <DataTable
                rows={runs}
                columns={columns}
                rowHeight={ROW_HEIGHT}
                onRowClick={({ row }) => navigate(String(row.id))}
              />
            </>
          )
        }
      </Loaded>
    </>
  );
}
