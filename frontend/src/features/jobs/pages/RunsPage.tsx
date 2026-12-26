import type { GridColDef } from "@mui/x-data-grid";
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
import { RUN_ACTIONS_WIDTH, useRunActions } from "../../../shared/useRunActions";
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

// Fits the progress bar and the Resume button.
const ROW_HEIGHT = 53;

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
      renderCell: ({ row }) => <StrongCell suffix={runNumber(row)}>{row.title}</StrongCell>,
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
            label={`${runTitle(row)} progress`}
            caption={describeProgress(row)}
          />
        </CellBox>
      ),
    },
    {
      field: "requested_by",
      headerName: "Started by",
      width: 150,
      valueGetter: (_value, row) => row.requested_by.full_name,
    },
    {
      field: "actions",
      headerName: "",
      width: RUN_ACTIONS_WIDTH,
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
