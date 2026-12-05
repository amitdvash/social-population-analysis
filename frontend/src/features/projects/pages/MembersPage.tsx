import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";

import {
  CellBox,
  DataTable,
  FormDialog,
  PageHeader,
  SelectField,
  StrongCell,
} from "../../../design-system";
import { formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  addMember,
  listAddableUsers,
  listMembers,
  removeMember,
  type Member,
  type User,
} from "../api";

const ROLE_LABELS: Record<Member["role"], string> = { owner: "Owner", member: "Member" };

/** Who can see the project; the owner adds and removes members here. */
export function MembersPage() {
  const projectId = useProjectId();
  const [version, setVersion] = useState(0);
  const { load, retry } = useLoad(() => listMembers(projectId), `${projectId}:${version}`);
  const [addableUsers, setAddableUsers] = useState<User[] | null>(null);
  const [chosenEmail, setChosenEmail] = useState("");
  const [removing, setRemoving] = useState<Member | null>(null);

  const reload = () => setVersion((previous) => previous + 1);

  async function openAddDialog() {
    setAddableUsers(await listAddableUsers(projectId));
  }

  function closeAddDialog() {
    setAddableUsers(null);
    setChosenEmail("");
  }

  async function add() {
    await addMember(projectId, chosenEmail);
    closeAddDialog();
    reload();
  }

  async function remove() {
    if (!removing) return;
    await removeMember(projectId, removing.user_id);
    setRemoving(null);
    reload();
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
      valueFormatter: (value: Member["role"]) => ROLE_LABELS[value],
    },
    {
      field: "added_at",
      headerName: "Added",
      width: 130,
      valueFormatter: (value: string) => formatDate(value),
    },
    {
      field: "actions",
      headerName: "",
      width: 116,
      sortable: false,
      align: "right",
      renderCell: ({ row }) =>
        row.role === "owner" ? null : (
          <CellBox>
            <Button variant="text" onClick={() => setRemoving(row)}>
              Remove
            </Button>
          </CellBox>
        ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Members"
        description="People who can see this project and its data. Only the owner adds or removes members."
        action={
          <Button variant="contained" onClick={openAddDialog}>
            Add member
          </Button>
        }
      />
      <Loaded load={load} onRetry={retry} errorMessage="The members didn't load.">
        {(members) => (
          <DataTable rows={members} columns={columns} getRowId={(row) => row.user_id} />
        )}
      </Loaded>
      <FormDialog
        open={addableUsers !== null}
        title="Add member"
        confirmLabel="Add member"
        confirmDisabled={chosenEmail === ""}
        onConfirm={add}
        onCancel={closeAddDialog}
      >
        <SelectField
          label="User"
          placeholder="Choose a user"
          helperText="Only people with an account can be added. The admin creates accounts."
          value={chosenEmail}
          onChange={setChosenEmail}
          options={(addableUsers ?? []).map((user) => ({
            value: user.email,
            label: `${user.full_name} · ${user.email}`,
          }))}
        />
      </FormDialog>
      <FormDialog
        open={removing !== null}
        title={`Remove ${removing?.full_name ?? ""}?`}
        description="They lose access to this project and its data. Runs they started keep their results."
        confirmLabel="Remove member"
        destructive
        onConfirm={remove}
        onCancel={() => setRemoving(null)}
      />
    </>
  );
}
