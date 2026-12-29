import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { Link, useNavigate } from "react-router";

import { CellBox, DataTable, EmptyState, PageHeader, StrongCell } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatStarted } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { isActive, REFRESH_MS, type RunStatus } from "../../../shared/runs";
import { datasetLabel, runAuthorCount } from "../../../shared/runScope";
import { RunStatusBadge } from "../../../shared/RunStatusBadge";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  listQuestionnaireRuns,
  loadRunChoices,
  RUN_CHOICES_KEY,
  type QuestionnaireRun,
  type RunChoices,
} from "../api";
import { describeRunModel } from "../runModel";

type Row = {
  id: number;
  questionnaire: string;
  dataset: string;
  authors: number | null;
  model: string;
  status: RunStatus;
  started_at: string | null;
};

/** A run keeps only ids, and what they point to may be gone by now, e.g. a model off the list. */
function toRow(run: QuestionnaireRun, choices: RunChoices): Row {
  const { id, params, status, started_at } = run;
  const questionnaire = choices.questionnaires.find(
    (candidate) => candidate.questionnaire_id === params.questionnaire_id,
  );
  const dataset = choices.datasets.find((candidate) => candidate.id === params.dataset_id);
  return {
    id,
    questionnaire: questionnaire?.title ?? params.questionnaire_id,
    dataset: datasetLabel(dataset, params.dataset_id),
    authors: dataset ? runAuthorCount(run, dataset.report) : null,
    model: describeRunModel(params, choices.models),
    status,
    started_at,
  };
}

const columns: GridColDef<Row>[] = [
  {
    field: "questionnaire",
    headerName: "Questionnaire",
    flex: 1,
    minWidth: 180,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  { field: "dataset", headerName: "Dataset", width: 160 },
  {
    field: "authors",
    headerName: "Authors",
    width: 110,
    valueFormatter: (value: Row["authors"]) => (value === null ? "—" : formatCount(value)),
  },
  { field: "model", headerName: "LLM", width: 240 },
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
    field: "started_at",
    headerName: "Started",
    width: 130,
    valueFormatter: (value: Row["started_at"]) => (value === null ? "—" : formatStarted(value)),
  },
];

/** The project's questionnaire runs; opening one shows its results, or its progress until then. */
export function QuestionnaireRunsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const runs = useLoad(["questionnaireRuns", projectId], () => listQuestionnaireRuns(projectId), {
    refreshAfter: (loaded) => (loaded.some(isActive) ? REFRESH_MS : false),
  });
  const choices = useLoad([...RUN_CHOICES_KEY, projectId], () => loadRunChoices(projectId));

  return (
    <>
      <PageHeader
        title="Questionnaires"
        description="Questionnaire runs in this project. Open one to see its progress or its results."
        action={
          <Box sx={{ display: "flex", gap: tokens.space.sm }}>
            <Button variant="outlined" component={Link} to="library">
              Questionnaire library
            </Button>
            <Button variant="contained" component={Link} to="new">
              Run questionnaire
            </Button>
          </Box>
        }
      />
      <Loaded
        load={runs.load}
        onRetry={runs.retry}
        errorMessage="The questionnaire runs didn't load."
      >
        {(loadedRuns) =>
          loadedRuns.length === 0 ? (
            <EmptyState
              title="No questionnaire runs yet"
              description="Run a questionnaire on one of this project's datasets."
            />
          ) : (
            <Loaded
              load={choices.load}
              onRetry={choices.retry}
              errorMessage="The questionnaire runs didn't load."
            >
              {(loadedChoices) => (
                <DataTable
                  rows={loadedRuns.map((run) => toRow(run, loadedChoices))}
                  columns={columns}
                  onRowClick={({ row }) =>
                    navigate(
                      row.status === "succeeded"
                        ? `/projects/${projectId}/questionnaires/${row.id}`
                        : `/projects/${projectId}/runs/${row.id}`,
                    )
                  }
                />
              )}
            </Loaded>
          )
        }
      </Loaded>
    </>
  );
}
