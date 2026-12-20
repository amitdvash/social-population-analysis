import type { GridColDef } from "@mui/x-data-grid";

import { DataTable, EmptyState, PageHeader, StrongCell } from "../../../design-system";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listQuestionnaires, type Questionnaire } from "../api";
import { capitalize, scaleRange } from "../scores";

const columns: GridColDef<Questionnaire>[] = [
  {
    field: "title",
    headerName: "Name",
    flex: 1,
    minWidth: 260,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  {
    field: "traits",
    headerName: "Measures",
    flex: 2,
    minWidth: 200,
    valueGetter: (_value, row) => row.traits.map(capitalize).join(", "),
  },
  {
    field: "items",
    headerName: "Items",
    width: 80,
    valueGetter: (_value, row) => row.items.length,
  },
  { field: "scale", headerName: "Scale", width: 90, valueGetter: (_value, row) => scaleRange(row) },
  { field: "language", headerName: "Language", width: 110 },
  { field: "version", headerName: "Version", width: 100 },
];

/** Questionnaires › Library: the questionnaires a run can use, the same in every project. */
export function QuestionnaireLibraryPage() {
  const projectId = useProjectId();
  const { load, retry } = useLoad(["questionnaires"], listQuestionnaires);

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: "Questionnaires", to: `/projects/${projectId}/questionnaires` },
          { label: "Library" },
        ]}
        title="Questionnaire library"
        description="The questionnaires you can run in any project."
      />
      <Loaded load={load} onRetry={retry} errorMessage="The questionnaire library didn't load.">
        {(questionnaires) =>
          questionnaires.length === 0 ? (
            <EmptyState
              title="No questionnaires yet"
              description="No questionnaire is set up on this server."
            />
          ) : (
            <DataTable
              rows={questionnaires}
              columns={columns}
              getRowId={(questionnaire) => questionnaire.questionnaire_id}
            />
          )
        }
      </Loaded>
    </>
  );
}
