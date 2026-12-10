import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { useNavigate } from "react-router";

import {
  DataTable,
  EmptyState,
  FormDialog,
  PageHeader,
  StrongCell,
  TextInputField,
} from "../../../design-system";
import { formatSince } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import { createProject, listProjects, type ProjectSummary } from "../api";

const columns: GridColDef<ProjectSummary>[] = [
  {
    field: "name",
    headerName: "Name",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  { field: "owner_name", headerName: "Owner", width: 200 },
  { field: "member_count", headerName: "Members", width: 110 },
  { field: "dataset_count", headerName: "Datasets", width: 110 },
  {
    field: "last_activity_at",
    headerName: "Last activity",
    width: 150,
    valueFormatter: (value: string) => formatSince(value),
  },
];

/** The user's projects; opening one goes to its Overview. */
export function ProjectsPage() {
  const navigate = useNavigate();
  const { load, retry } = useLoad(["projects"], listProjects);
  const reloadAfterChange = useReloadAfterChange();
  const [isCreating, setIsCreating] = useState(false);
  const [name, setName] = useState("");

  async function create() {
    const project = await createProject(name);
    // The project's pages look it up in the cached list, so it must include it first.
    await reloadAfterChange();
    navigate(`/projects/${project.id}`);
  }

  function closeDialog() {
    setIsCreating(false);
    setName("");
  }

  const newProject = (
    <Button variant="contained" onClick={() => setIsCreating(true)}>
      New project
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Projects"
        description="Projects you are a member of. Only members and the admin can see a project."
        action={newProject}
      />
      <Loaded load={load} onRetry={retry} errorMessage="The projects didn't load.">
        {(projects) =>
          projects.length === 0 ? (
            <EmptyState
              title="No projects yet"
              description="Create a project, or ask a project owner to add you to theirs."
            />
          ) : (
            <DataTable
              rows={projects}
              columns={columns}
              onRowClick={({ row }) => navigate(`/projects/${row.id}`)}
            />
          )
        }
      </Loaded>
      <FormDialog
        open={isCreating}
        title="New project"
        description="You become the owner. You can add members after the project is created."
        confirmLabel="Create project"
        confirmDisabled={name.trim() === ""}
        onConfirm={create}
        onCancel={closeDialog}
      >
        <TextInputField
          label="Project name"
          placeholder="e.g. Nurses burnout 2026"
          helperText="Must be unique in the lab."
          value={name}
          onChange={setName}
          maxLength={100}
        />
      </FormDialog>
    </>
  );
}
