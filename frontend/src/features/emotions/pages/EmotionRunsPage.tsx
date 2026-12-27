import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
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
  TextInputField,
} from "../../../design-system";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { useNotReadyReason } from "../../../shared/features";
import { formatCount, formatStarted } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { NotReadyCallout } from "../../../shared/NotReadyCallout";
import { runActionsWidth, useRunActions } from "../../../shared/useRunActions";
import {
  describeProgress,
  isActive,
  percentDone,
  REFRESH_MS,
  type ListedRun,
  type Run,
} from "../../../shared/runs";
import { describeRunScope } from "../../../shared/runScope";
import { RunStatusBadge } from "../../../shared/RunStatusBadge";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listEmotionRuns, runAuthorCount, runDatasetId } from "../api";
import { RunEmotionsDialog } from "../components/RunEmotionsDialog";

// Fits a dataset's name and two lines of the run's scope, as Runs fits a title and a number.
const ROW_HEIGHT = 72;
// As wide as the results page's filters.
const SEARCH_WIDTH = 320;
const SCOPE_LINES = 2;

/**
 * The run's dataset, and below it what the run chose to analyze in up to two lines; all of
 * both on hover. One column for both, so the list fits a 1280 px screen.
 */
function DatasetAndScopeCell({ dataset, scope }: { dataset: string; scope: string }) {
  return (
    <Box
      title={`${dataset}\n${scope}`}
      sx={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%" }}
    >
      <Typography variant="body" noWrap>
        {dataset}
      </Typography>
      <Typography
        variant="small"
        sx={{
          color: "text.secondary",
          display: "-webkit-box",
          WebkitBoxOrient: "vertical",
          WebkitLineClamp: SCOPE_LINES,
          overflow: "hidden",
          // DataGrid cells do not wrap, and a dataset or population name can be one long word.
          whiteSpace: "normal",
          overflowWrap: "anywhere",
        }}
      >
        {scope}
      </Typography>
    </Box>
  );
}

/**
 * The runs a search finds: by number, "12" or "#12", only that run; otherwise each run
 * whose dataset's name holds the text, in any case.
 */
function findRuns(runs: Run[], search: string, datasetName: (run: Run) => string): Run[] {
  const text = search.trim();
  if (text === "") return runs;
  const number = /^#?(\d+)$/.exec(text);
  if (number) return runs.filter((run) => run.id === Number(number[1]));
  const lower = text.toLowerCase();
  return runs.filter((run) => datasetName(run).toLowerCase().includes(lower));
}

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
  const { buttonsFor, feedback } = useRunActions(projectId);
  const [isRunDialogOpen, setIsRunDialogOpen] = useState(false);
  const [search, setSearch] = useState("");

  const datasetOf = (run: Run): DatasetOut | undefined =>
    datasetList.find((candidate) => candidate.id === runDatasetId(run));
  // A run keeps only the dataset's id, and the dataset may be gone by now.
  const datasetName = (run: Run) => datasetOf(run)?.name ?? `Dataset #${runDatasetId(run)}`;
  const openRun = (run: Run) =>
    navigate(
      run.status === "succeeded"
        ? `/projects/${projectId}/emotions/${run.id}`
        : `/projects/${projectId}/runs/${run.id}`,
    );

  const shownRuns = runs.load.state === "done" ? findRuns(runs.load.data, search, datasetName) : [];

  // A 1280 px screen leaves the table 966 px beside the menu. The fixed columns make 646 px and
  // the actions 50 to 224 px, so Dataset and scope gets 270 px with no button and 173 px with
  // Stop and Cancel, enough for its header; on a run queued for over an hour it gets 96 px and
  // its text is cut short.
  const columns: GridColDef<ListedRun>[] = [
    {
      field: "id",
      headerName: "Run",
      width: 64,
      renderCell: ({ value }) => <StrongCell>#{value}</StrongCell>,
    },
    {
      field: "dataset",
      headerName: "Dataset and scope",
      flex: 1,
      minWidth: 90,
      valueGetter: (_value, row) => datasetName(row),
      renderCell: ({ row, value }) => (
        <DatasetAndScopeCell
          dataset={value as string}
          // Without its dataset (gone, or not loaded yet) a choice reads by population name,
          // and the authors without one as "No population".
          scope={describeRunScope(row.params, datasetOf(row)?.report.population_counts !== null)}
        />
      ),
    },
    {
      field: "authors",
      headerName: "Authors",
      width: 98,
      valueGetter: (_value, row) => {
        if (row.selection) return row.selection.authors;
        const dataset = datasetOf(row);
        return dataset ? runAuthorCount(row, dataset.report) : null;
      },
      valueFormatter: (value: number | null) => (value === null ? "—" : formatCount(value)),
    },
    {
      field: "posts",
      headerName: "Posts",
      // Room for a count in the millions.
      width: 96,
      // Recorded when a run starts; blank before, and for runs from before runs recorded it.
      valueGetter: (_value, row) => row.selection?.posts ?? null,
      valueFormatter: (value: number | null) => (value === null ? "" : formatCount(value)),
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
      // Fits "1 / 1 batches" beside "100%".
      width: 148,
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
      // Fits "Today 09:34".
      width: 112,
      valueFormatter: (value: Run["started_at"]) => (value === null ? "—" : formatStarted(value)),
    },
    {
      field: "actions",
      headerName: "",
      width: runActionsWidth(shownRuns),
      sortable: false,
      align: "right",
      renderCell: ({ row }) => <CellBox>{buttonsFor(row)}</CellBox>,
    },
  ];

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
            <>
              <Box
                component="form"
                role="search"
                aria-label="Runs"
                sx={{ width: SEARCH_WIDTH, maxWidth: "100%" }}
                onSubmit={(event: React.FormEvent) => {
                  event.preventDefault();
                  if (shownRuns.length === 1) openRun(shownRuns[0]);
                }}
              >
                <TextInputField
                  label="Find a run"
                  value={search}
                  onChange={setSearch}
                  placeholder="Run number or dataset"
                  helperText="Enter opens the run when only one matches."
                />
              </Box>
              {datasets.load.state === "error" && (
                <Callout tone="warning">
                  The datasets didn't load, so the runs show no dataset names or author counts.{" "}
                  <Button variant="text" onClick={datasets.retry}>
                    Try again
                  </Button>
                </Callout>
              )}
              {feedback(loadedRuns)}
              {shownRuns.length === 0 ? (
                <EmptyState
                  title={`No run matches "${search.trim()}"`}
                  description="Search by run number, like 12 or #12, or by part of a dataset's name."
                  action={
                    <Button variant="outlined" onClick={() => setSearch("")}>
                      Clear search
                    </Button>
                  }
                />
              ) : (
                <DataTable
                  rows={shownRuns}
                  columns={columns}
                  rowHeight={ROW_HEIGHT}
                  onRowClick={({ row }) => openRun(row)}
                />
              )}
            </>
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
