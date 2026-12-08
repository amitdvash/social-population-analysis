import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { useNavigate } from "react-router";

import { ApiError } from "../../../api/client";
import {
  Callout,
  CellBox,
  DataTable,
  FormDialog,
  PageHeader,
  SelectField,
  StrongCell,
  TextInputField,
} from "../../../design-system";
import { formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useCurrentUser } from "../../accounts/session";
import { addMember, listMembers, removeMember, type Member, type ProjectRole } from "../api";
import { ROLE_LABELS, useProject } from "../project";

const ERROR_MESSAGES: Record<string, string> = {
  user_not_found:
    "No active user has this email. Check the spelling, or ask an admin to create the account.",
  already_member: "This user is already in the project.",
  project_owner_required: "Only a project owner can add or remove members.",
  last_active_owner:
    "A project needs at least one active owner. Add another owner before removing this one.",
};

function errorMessage(error: unknown): string {
  const known = error instanceof ApiError ? ERROR_MESSAGES[error.code] : undefined;
  return known ?? "Something went wrong. Check your connection and try again.";
}

const ROLE_OPTIONS = [
  { value: "member", label: ROLE_LABELS.member },
  { value: "owner", label: ROLE_LABELS.owner },
];

/** Who can see the project; an owner adds and removes members here. */
export function MembersPage() {
  const project = useProject();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();
  const canManage = project.my_role === "owner" || currentUser.role === "admin";
  const [version, setVersion] = useState(0);
  const { load, retry } = useLoad(() => listMembers(project.id), `${project.id}:${version}`);
  const [isAdding, setIsAdding] = useState(false);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<ProjectRole>("member");
  const [removing, setRemoving] = useState<Member | null>(null);
  const [dialogError, setDialogError] = useState("");

  const reload = () => setVersion((previous) => previous + 1);

  function closeAddDialog() {
    setIsAdding(false);
    setEmail("");
    setRole("member");
    setDialogError("");
  }

  function closeRemoveDialog() {
    setRemoving(null);
    setDialogError("");
  }

  async function add() {
    try {
      await addMember(project.id, email.trim(), role);
    } catch (error) {
      setDialogError(errorMessage(error));
      return;
    }
    closeAddDialog();
    reload();
  }

  async function remove() {
    if (!removing) return;
    try {
      await removeMember(project.id, removing.user_id);
    } catch (error) {
      setDialogError(errorMessage(error));
      return;
    }
    const removedMyself = removing.user_id === currentUser.id;
    closeRemoveDialog();
    if (removedMyself && currentUser.role !== "admin") navigate("/");
    else reload();
  }

  const columns: GridColDef<Member>[] = [
    {
      field: "full_name",
      headerName: "Name",
      flex: 1,
      renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
    },
    { field: "email", headerName: "Email", width: 260 },
    {
      field: "role",
      headerName: "Role",
      width: 110,
      valueFormatter: (value: ProjectRole) => ROLE_LABELS[value],
    },
    {
      field: "added_at",
      headerName: "Added",
      width: 130,
      valueFormatter: (value: string) => formatDate(value),
    },
    ...(canManage
      ? [
          {
            field: "actions",
            headerName: "",
            width: 116,
            sortable: false,
            align: "right",
            renderCell: ({ row }) => (
              <CellBox>
                <Button variant="text" onClick={() => setRemoving(row)}>
                  Remove
                </Button>
              </CellBox>
            ),
          } satisfies GridColDef<Member>,
        ]
      : []),
  ];

  return (
    <>
      <PageHeader
        title="Members"
        description="People who can see this project and its data. Only an owner or the admin adds or removes members."
        action={
          canManage ? (
            <Button variant="contained" onClick={() => setIsAdding(true)}>
              Add member
            </Button>
          ) : undefined
        }
      />
      <Loaded load={load} onRetry={retry} errorMessage="The members didn't load.">
        {(members) => (
          <DataTable rows={members} columns={columns} getRowId={(row) => row.user_id} />
        )}
      </Loaded>
      <FormDialog
        open={isAdding}
        title="Add member"
        confirmLabel="Add member"
        confirmDisabled={email.trim() === ""}
        onConfirm={add}
        onCancel={closeAddDialog}
      >
        <TextInputField
          label="Email"
          type="email"
          placeholder="name@example.com"
          helperText="The email of an existing account. The admin creates accounts."
          error={dialogError}
          value={email}
          onChange={setEmail}
        />
        <SelectField
          label="Role"
          value={role}
          onChange={(value) => setRole(value as ProjectRole)}
          options={ROLE_OPTIONS}
          helperText="Owners also add and remove members."
        />
      </FormDialog>
      <FormDialog
        open={removing !== null}
        title={`Remove ${removing?.full_name ?? ""}?`}
        description="They lose access to this project and its data. Runs they started keep their results."
        confirmLabel="Remove member"
        destructive
        onConfirm={remove}
        onCancel={closeRemoveDialog}
      >
        {dialogError && <Callout tone="warning">{dialogError}</Callout>}
      </FormDialog>
    </>
  );
}
