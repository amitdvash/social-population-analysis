import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { Link, useNavigate } from "react-router";

import {
  CellBox,
  DataTable,
  EmptyState,
  PageHeader,
  StatusBadge,
  StrongCell,
} from "../../../design-system";
import { formatCount, formatStarted } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listQuestionnaireRuns, type QuestionnaireRun } from "../api";

const columns: GridColDef<QuestionnaireRun>[] = [
  {
    field: "questionnaire",
    headerName: "Questionnaire",
    flex: 1,
    renderCell: ({ row }) => <StrongCell>{`${row.questionnaire} · ${row.measures}`}</StrongCell>,
  },
  { field: "dataset_name", headerName: "Dataset", width: 210 },
  {
    field: "authors_scored",
    headerName: "Authors scored",
    width: 150,
    valueGetter: (_value, row) =>
      `${formatCount(row.authors_scored)} / ${formatCount(row.authors_total)}`,
  },
  {
    field: "llm",
    headerName: "LLM",
    width: 110,
    valueFormatter: (value: QuestionnaireRun["llm"]) => (value === "free" ? "Free" : "Paid"),
  },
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
    field: "started_at",
    headerName: "Started",
    width: 120,
    valueFormatter: (value: string) => formatStarted(value),
  },
];

/** The project's questionnaire runs; opening one shows its scores. */
export function QuestionnaireRunsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const { load, retry } = useLoad(["questionnaireRuns", projectId], () =>
    listQuestionnaireRuns(projectId),
  );

  const runQuestionnaire = (
    <Button variant="contained" component={Link} to="new">
      Run questionnaire
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Questionnaires"
        description="Questionnaire runs in this project. Open one to see the scores."
        action={runQuestionnaire}
      />
      <Loaded load={load} onRetry={retry} errorMessage="The questionnaire runs didn't load.">
        {(runs) =>
          runs.length === 0 ? (
            <EmptyState
              title="No questionnaire runs yet"
              description="Run a questionnaire from the library on one of this project's datasets."
            />
          ) : (
            <DataTable
              rows={runs}
              columns={columns}
              onRowClick={({ row }) => navigate(String(row.id))}
            />
          )
        }
      </Loaded>
    </>
  );
}
