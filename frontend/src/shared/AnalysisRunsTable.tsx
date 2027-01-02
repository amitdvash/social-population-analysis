import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { useNavigate } from "react-router";

import {
  CellBox,
  DataTable,
  EmptyState,
  ProgressBar,
  StrongCell,
  TextInputField,
} from "../design-system";
import type { DatasetOut } from "./datasets";
import { formatCount, formatStarted } from "./format";
import { describeProgress, percentDone, type ListedRun } from "./runs";
import { runAuthorCount } from "./runScope";
import { RunStatusBadge } from "./RunStatusBadge";
import { runActionsWidth, useRunActions } from "./useRunActions";

// Fits a name of one line and two lines of the run's scope, as Runs fits a title and a number.
const ROW_HEIGHT = 72;
const NAME_LINE_HEIGHT = 20;
const DETAIL_LINE_HEIGHT = 16;
// As wide as the results page's filters.
const SEARCH_WIDTH = 320;
const SCOPE_LINES = 2;
// The most that still needs no scrolling at 1280 px beside Stop and Cancel, also in a browser
// whose page scrollbar takes width. Squeezed more, the names are a few letters each.
const NAME_MIN_WIDTH = 112;

const NAME_SEPARATOR = " · ";

type NameAndScopeCellProps = { name: string[]; detail: string | undefined; scope: string };

/**
 * The run's name, each part in a line of its own so a long one never hides the next, below it
 * any detail in one line, and what the run chose to analyze in up to two; all of it on hover.
 * One column for all, so the list fits a 1280 px screen.
 */
function NameAndScopeCell({ name, detail, scope }: NameAndScopeCellProps) {
  return (
    <Box
      title={[name.join(NAME_SEPARATOR), detail, scope].filter(Boolean).join("\n")}
      sx={{ display: "flex", flexDirection: "column", justifyContent: "center", height: "100%" }}
    >
      {name.map((part, index) => (
        <Typography key={index} variant="body" noWrap>
          {part}
        </Typography>
      ))}
      {detail && (
        <Typography variant="small" noWrap sx={{ color: "text.secondary" }}>
          {detail}
        </Typography>
      )}
      <Typography
        variant="small"
        sx={{
          color: "text.secondary",
          display: "-webkit-box",
          WebkitBoxOrient: "vertical",
          WebkitLineClamp: SCOPE_LINES,
          overflow: "hidden",
          // DataGrid cells do not wrap, and a run's or population's name can be one long word.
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
 * whose name holds the text, in any case.
 */
function findRuns<Row extends ListedRun>(
  runs: Row[],
  search: string,
  nameOf: (run: Row) => string,
): Row[] {
  const text = search.trim();
  if (text === "") return runs;
  const number = /^#?(\d+)$/.exec(text);
  if (number) return runs.filter((run) => run.id === Number(number[1]));
  const lower = text.toLowerCase();
  return runs.filter((run) => nameOf(run).toLowerCase().includes(lower));
}

type AnalysisRunsTableProps<Row extends ListedRun> = {
  projectId: number;
  /** The analysis's part of the address, whose page with a run's number shows its results. */
  feature: string;
  runs: Row[];
  /** The header of the column with each run's name and scope. */
  nameHeader: string;
  /** The parts that tell the analysis's runs apart, e.g. the dataset; the search looks in them. */
  nameOf: (run: Row) => string[];
  scopeOf: (run: Row) => string;
  /** What else tells two runs of one name apart, e.g. their model. */
  detailOf?: (run: Row) => string;
  /** For an analysis that reads only some of the matching posts: at most how many per author. */
  maxPostsPerAuthor?: (run: Row) => number;
  /** The run's dataset, for the authors of a run that recorded no count. */
  datasetOf: (run: Row) => DatasetOut | undefined;
  searchPlaceholder: string;
  /** What can be searched for, shown when no run matches. */
  searchAdvice: string;
  /** Shown above the table, e.g. that the names didn't load. */
  warning?: React.ReactNode;
};

/**
 * One analysis's runs with a search, the same for every analysis; a finished run opens its
 * results, any other its progress. Stop keeps a run to resume later, Cancel ends it for good.
 */
export function AnalysisRunsTable<Row extends ListedRun>({
  projectId,
  feature,
  runs,
  nameHeader,
  nameOf,
  scopeOf,
  detailOf,
  maxPostsPerAuthor,
  datasetOf,
  searchPlaceholder,
  searchAdvice,
  warning,
}: AnalysisRunsTableProps<Row>) {
  const navigate = useNavigate();
  const { buttonsFor, feedback } = useRunActions(projectId);
  const [search, setSearch] = useState("");
  const fullNameOf = (run: Row) => nameOf(run).join(NAME_SEPARATOR);
  const shownRuns = findRuns(runs, search, fullNameOf);
  const nameLines = Math.max(1, ...shownRuns.map((run) => nameOf(run).length));
  const rowHeight =
    ROW_HEIGHT + (nameLines - 1) * NAME_LINE_HEIGHT + (detailOf ? DETAIL_LINE_HEIGHT : 0);
  const openRun = (run: Row) =>
    navigate(
      run.status === "succeeded"
        ? `/projects/${projectId}/${feature}/${run.id}`
        : `/projects/${projectId}/runs/${run.id}`,
    );

  // A 1280 px screen leaves the table 966 px beside the menu. The fixed columns make 686 px and
  // the actions 50 to 224 px, so the name and scope get 228 px with no button, 173 px with
  // Resume and 131 px with Stop and Cancel. On a run queued for over an hour, with all three,
  // the name keeps NAME_MIN_WIDTH and the table scrolls sideways.
  const columns: GridColDef<Row>[] = [
    {
      field: "id",
      headerName: "Run",
      width: 64,
      renderCell: ({ value }) => <StrongCell>#{value}</StrongCell>,
    },
    {
      field: "name",
      headerName: nameHeader,
      flex: 1,
      minWidth: NAME_MIN_WIDTH,
      valueGetter: (_value, row) => fullNameOf(row),
      renderCell: ({ row }) => (
        <NameAndScopeCell name={nameOf(row)} detail={detailOf?.(row)} scope={scopeOf(row)} />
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
      // Fits "≤ 1,600,000".
      width: 110,
      // Recorded when a run starts; blank before, and for runs from before runs recorded it.
      valueGetter: (_value, row) => {
        if (!row.selection) return null;
        const { authors, posts } = row.selection;
        return maxPostsPerAuthor ? Math.min(posts, authors * maxPostsPerAuthor(row)) : posts;
      },
      valueFormatter: (value: number | null) =>
        value === null ? "" : `${maxPostsPerAuthor ? "≤ " : ""}${formatCount(value)}`,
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
      // Fits "400 / 400 batches" beside "100%".
      width: 170,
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
      // Fits a date with its year, "29 Nov 2026".
      width: 116,
      valueFormatter: (value: Row["started_at"]) => (value === null ? "—" : formatStarted(value)),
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

  return (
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
          placeholder={searchPlaceholder}
          helperText="Enter opens the run when only one matches."
        />
      </Box>
      {warning}
      {feedback(runs)}
      {shownRuns.length === 0 ? (
        <EmptyState
          title={`No run matches "${search.trim()}"`}
          description={searchAdvice}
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
          rowHeight={rowHeight}
          onRowClick={({ row }) => openRun(row)}
        />
      )}
    </>
  );
}
