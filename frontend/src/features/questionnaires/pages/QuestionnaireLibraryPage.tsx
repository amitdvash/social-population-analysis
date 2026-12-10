import Button from "@mui/material/Button";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { Link } from "react-router";

import { DataTable, EmptyState, PageHeader, StrongCell } from "../../../design-system";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { listQuestionnaires, type Questionnaire } from "../api";

const FILTERS = {
  All: () => true,
  Public: (questionnaire: Questionnaire) => questionnaire.is_public,
  Mine: (questionnaire: Questionnaire) => questionnaire.is_mine,
};
type Filter = keyof typeof FILTERS;

const columns: GridColDef<Questionnaire>[] = [
  {
    field: "name",
    headerName: "Name",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  { field: "measures", headerName: "Measures", width: 180 },
  {
    field: "items",
    headerName: "Items",
    width: 80,
    valueGetter: (_value, row) => row.items.length,
  },
  {
    field: "scale",
    headerName: "Scale",
    width: 90,
    valueGetter: (_value, row) => `${row.scale_min}–${row.scale_max}`,
  },
  {
    field: "is_public",
    headerName: "Visibility",
    width: 110,
    valueFormatter: (value: boolean) => (value ? "Public" : "Private"),
  },
  { field: "added_by", headerName: "Added by", width: 180 },
];

/** The lab's validated questionnaires, which any project can run. */
export function QuestionnaireLibraryPage() {
  const { load, retry } = useLoad(["questionnaires"], listQuestionnaires);
  const [filter, setFilter] = useState<Filter>("All");

  return (
    <>
      <PageHeader
        title="Questionnaire library"
        description="Validated questionnaires you can run in any project. Public ones are shared with everyone in the lab."
        action={
          <Button variant="contained" component={Link} to="new">
            Add questionnaire
          </Button>
        }
      />
      <Tabs value={filter} onChange={(_event, value: Filter) => setFilter(value)}>
        {Object.keys(FILTERS).map((label) => (
          <Tab key={label} label={label} value={label} />
        ))}
      </Tabs>
      <Loaded load={load} onRetry={retry} errorMessage="The questionnaire library didn't load.">
        {(questionnaires) => {
          const shown = questionnaires.filter(FILTERS[filter]);
          return shown.length === 0 ? (
            <EmptyState
              title="No questionnaires here"
              description={
                filter === "Mine"
                  ? "Questionnaires you add appear here."
                  : "Add a validated questionnaire to run it in your projects."
              }
            />
          ) : (
            <DataTable rows={shown} columns={columns} />
          );
        }}
      </Loaded>
    </>
  );
}
