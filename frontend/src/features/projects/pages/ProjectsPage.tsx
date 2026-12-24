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
import { formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import { createProject, listProjects, type Project } from "../api";
import { roleLabel } from "../project";

const columns: GridColDef<Project>[] = [
  {
    field: "name",
    headerName: "Name",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  {
    field: "created_at",
    headerName: "Created",
    width: 150,
    valueFormatter: (value: string) => formatDate(value),
  },
  {
    field: "my_role",
    headerName: "My role",
    width: 130,
    valueFormatter: (value: Project["my_role"]) => roleLabel(value),
  },
];

/** The user's projects; opening one goes to its Statistics. */
export function ProjectsPage() {
  const navigate = useNavigate();
  const { load, retry } = useLoad(["projects"], listProjects);
  const reloadAfterChange = useReloadAfterChange();
  const [isCreating, setIsCreating] = useState(false);
  const [name, setName] = useState("");
  const [createError, setCreateError] = useState("");

  async function create() {
    try {
      const project = await createProject(name);
      // The top-bar switcher shows the cached list, which must include the new project.
      await reloadAfterChange();
      navigate(`/projects/${project.id}`);
    } catch {
      setCreateError("The project wasn't created. Check your connection and try again.");
    }
  }

  function closeDialog() {
    setIsCreating(false);
    setName("");
    setCreateError("");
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
          helperText="Up to 100 characters."
          error={createError}
          value={name}
          onChange={setName}
          maxLength={100}
        />
      </FormDialog>
    </>
  );
}
