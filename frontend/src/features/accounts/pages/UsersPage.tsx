import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";

import { ApiError } from "../../../api/client";
import {
  Callout,
  CellBox,
  CheckboxField,
  DataTable,
  FormDialog,
  KeyValueList,
  PageHeader,
  SelectField,
  StrongCell,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatSince } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import {
  createUser,
  generateTemporaryPassword,
  listUsers,
  resetPassword,
  updateUser,
  type Role,
  type UserAccount,
  type UserChanges,
} from "../api";
import { useCurrentUser } from "../session";

// Fits the row's text buttons.
const ROW_HEIGHT = 53;
// Enough to catch a typo, not a full address check: the server validates and the user
// confirms the address by logging in.
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const ROLE_LABELS: Record<Role, string> = { admin: "Admin", user: "User" };
const ROLE_OPTIONS = [
  { value: "user", label: ROLE_LABELS.user },
  { value: "admin", label: ROLE_LABELS.admin },
];

const EMAIL_TAKEN_MESSAGE = "Another user already has this email. Use a different one.";

const GENERAL_ERROR = "Something went wrong. Check your connection and try again.";

type FieldErrors = { email?: string; full_name?: string };

// A broken field rule is a 422 `validation_error` whose `details` name each field.
function fieldErrorsOf(error: ApiError): { fields: FieldErrors; other: string[] } {
  const fields: FieldErrors = {};
  const other: string[] = [];
  const details = Array.isArray(error.details) ? error.details : [];
  for (const detail of details as { field?: string; message?: string }[]) {
    // Pydantic prefixes the message of a failed field rule.
    const message = (detail.message ?? "").replace(/^Value error, /, "");
    if (!message) continue;
    if (detail.field === "email" || detail.field === "full_name") fields[detail.field] = message;
    else other.push(message);
  }
  return { fields, other };
}

type TemporaryPassword = { userName: string; password: string };

/** Admin › Users: create and edit accounts, reset passwords, deactivate and reactivate. */
export function UsersPage() {
  const currentUser = useCurrentUser();
  const [showDeactivated, setShowDeactivated] = useState(false);
  const { load, retry } = useLoad(["users", showDeactivated], () => listUsers(showDeactivated));
  const reloadAfterChange = useReloadAfterChange();
  // "new" is the create dialog; a user is the edit dialog for that user.
  const [formFor, setFormFor] = useState<UserAccount | "new" | null>(null);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("user");
  const [serverErrors, setServerErrors] = useState<FieldErrors>({});
  const [dialogError, setDialogError] = useState("");
  const [rowError, setRowError] = useState("");
  const [temporary, setTemporary] = useState<TemporaryPassword | null>(null);
  const [deactivating, setDeactivating] = useState<UserAccount | null>(null);
  const [resetting, setResetting] = useState<UserAccount | null>(null);

  const editing = formFor !== null && formFor !== "new" ? formFor : null;
  const isEditingMyself = editing?.id === currentUser.id;
  const changes = editing ? changesTo(editing) : {};
  const hasChanges = editing === null || Object.keys(changes).length > 0;

  function changesTo(user: UserAccount): UserChanges {
    return {
      ...(email.trim().toLowerCase() !== user.email.toLowerCase() && { email: email.trim() }),
      ...(fullName.trim() !== user.full_name && { full_name: fullName.trim() }),
      ...(role !== user.role && { role }),
    };
  }

  const emailError =
    email !== "" && !EMAIL_PATTERN.test(email.trim())
      ? "Enter an email address."
      : serverErrors.email;

  function openForm(user: UserAccount | "new") {
    setFormFor(user);
    setFullName(user === "new" ? "" : user.full_name);
    setEmail(user === "new" ? "" : user.email);
    setRole(user === "new" ? "user" : user.role);
    setServerErrors({});
    setDialogError("");
  }

  function closeForm() {
    setFormFor(null);
    setDialogError("");
  }

  function closeConfirm() {
    setDeactivating(null);
    setResetting(null);
    setDialogError("");
  }

  function showSaveError(error: unknown) {
    if (error instanceof ApiError && error.code === "email_taken") {
      setServerErrors({ email: EMAIL_TAKEN_MESSAGE });
    } else if (error instanceof ApiError && error.code === "validation_error") {
      const { fields, other } = fieldErrorsOf(error);
      setServerErrors(fields);
      setDialogError(other.join(" "));
    } else {
      setDialogError(GENERAL_ERROR);
    }
  }

  async function save() {
    try {
      if (editing) {
        await updateUser(editing.id, changes);
      } else {
        const password = generateTemporaryPassword();
        const created = await createUser(email.trim(), fullName.trim(), role, password);
        setTemporary({ userName: created.full_name, password });
      }
    } catch (error) {
      showSaveError(error);
      return;
    }
    closeForm();
    await reloadAfterChange();
  }

  async function deactivate() {
    if (!deactivating) return;
    try {
      await updateUser(deactivating.id, { is_active: false });
    } catch {
      setDialogError(GENERAL_ERROR);
      return;
    }
    closeConfirm();
    await reloadAfterChange();
  }

  async function reset() {
    if (!resetting) return;
    const password = generateTemporaryPassword();
    try {
      await resetPassword(resetting.id, password);
    } catch {
      setDialogError(GENERAL_ERROR);
      return;
    }
    setTemporary({ userName: resetting.full_name, password });
    closeConfirm();
  }

  async function reactivate(user: UserAccount) {
    setRowError("");
    try {
      await updateUser(user.id, { is_active: true });
    } catch {
      setRowError(`${user.full_name} wasn't reactivated. ${GENERAL_ERROR}`);
      return;
    }
    await reloadAfterChange();
  }

  const columns: GridColDef<UserAccount>[] = [
    {
      field: "full_name",
      headerName: "Name",
      flex: 1,
      renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
    },
    { field: "email", headerName: "Email", width: 220 },
    {
      field: "role",
      headerName: "Role",
      width: 90,
      valueFormatter: (value: Role) => ROLE_LABELS[value],
    },
    {
      field: "is_active",
      headerName: "Status",
      width: 120,
      renderCell: ({ value }) => (
        <CellBox>
          <Typography variant="body" sx={{ color: value ? "success.main" : "text.secondary" }}>
            {value ? "Active" : "Deactivated"}
          </Typography>
        </CellBox>
      ),
    },
    {
      field: "last_login_at",
      headerName: "Last login",
      width: 130,
      valueFormatter: (value: string | null) => (value ? formatSince(value) : "Never"),
    },
    {
      field: "actions",
      headerName: "",
      width: 380,
      sortable: false,
      align: "right",
      renderCell: ({ row }) => (
        <CellBox>
          <Box
            sx={{
              display: "flex",
              justifyContent: "flex-end",
              width: "100%",
              gap: tokens.space.sm,
            }}
          >
            <Button variant="text" onClick={() => openForm(row)}>
              Edit
            </Button>
            {/* Not on your own row: deactivating yourself locks you out, and a reset logs you out.
                You change your own password in Settings. */}
            {row.is_active && row.id !== currentUser.id && (
              <>
                <Button variant="text" onClick={() => setResetting(row)}>
                  Reset password
                </Button>
                <Button variant="text" onClick={() => setDeactivating(row)}>
                  Deactivate
                </Button>
              </>
            )}
            {!row.is_active && (
              <Button variant="text" onClick={() => reactivate(row)}>
                Reactivate
              </Button>
            )}
          </Box>
        </CellBox>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Users"
        description="Only the admin creates accounts. There is no self sign-up."
        action={
          <Button variant="contained" onClick={() => openForm("new")}>
            Create user
          </Button>
        }
      />
      <Box sx={{ mb: tokens.space.sm }}>
        <CheckboxField
          label="Show deactivated users"
          checked={showDeactivated}
          onChange={setShowDeactivated}
        />
      </Box>
      {rowError && (
        <Box sx={{ mb: tokens.space.md }}>
          <Callout tone="warning">{rowError}</Callout>
        </Box>
      )}
      <Loaded load={load} onRetry={retry} errorMessage="The users didn't load.">
        {(users) => <DataTable rows={users} columns={columns} rowHeight={ROW_HEIGHT} />}
      </Loaded>
      <FormDialog
        open={formFor !== null}
        title={editing ? "Edit user" : "Create user"}
        confirmLabel={editing ? "Save changes" : "Create user"}
        confirmDisabled={
          fullName.trim() === "" || email.trim() === "" || Boolean(emailError) || !hasChanges
        }
        onConfirm={save}
        onCancel={closeForm}
      >
        <TextInputField
          label="Full name"
          placeholder="e.g. Dana Levi"
          maxLength={100}
          error={serverErrors.full_name}
          value={fullName}
          onChange={(value) => {
            setFullName(value);
            setServerErrors((errors) => ({ ...errors, full_name: undefined }));
          }}
        />
        <TextInputField
          label="Email"
          type="email"
          placeholder="name@example.com"
          helperText="The user logs in with this email."
          error={emailError}
          value={email}
          onChange={(value) => {
            setEmail(value);
            setServerErrors((errors) => ({ ...errors, email: undefined }));
          }}
        />
        <SelectField
          label="Role"
          helperText={
            isEditingMyself
              ? "You can't change your own role. Ask another admin."
              : "Admins can create users and see every project."
          }
          disabled={isEditingMyself}
          value={role}
          onChange={(value) => setRole(value as Role)}
          options={ROLE_OPTIONS}
        />
        {!editing && (
          <Typography variant="small" sx={{ color: "text.secondary" }}>
            A temporary password is shown once after the user is created. Send it to the user; they
            change it at first login.
          </Typography>
        )}
        {dialogError && <Callout tone="warning">{dialogError}</Callout>}
      </FormDialog>
      <FormDialog
        open={temporary !== null}
        title="Temporary password"
        description={`Send this password to ${temporary?.userName ?? "the user"}. It is shown only now; they change it at first login.`}
        cancelLabel="Done"
        confirmLabel="Copy password"
        onConfirm={() => navigator.clipboard.writeText(temporary?.password ?? "")}
        onCancel={() => setTemporary(null)}
      >
        <KeyValueList items={[{ label: "Password", value: temporary?.password ?? "" }]} />
      </FormDialog>
      <FormDialog
        open={deactivating !== null}
        title={`Deactivate ${deactivating?.full_name ?? ""}?`}
        description="They can't log in until you reactivate them. Their projects, datasets and results stay."
        confirmLabel="Deactivate"
        destructive
        onConfirm={deactivate}
        onCancel={closeConfirm}
      >
        {dialogError && <Callout tone="warning">{dialogError}</Callout>}
      </FormDialog>
      <FormDialog
        open={resetting !== null}
        title={`Reset password for ${resetting?.full_name ?? ""}?`}
        description="Their current password stops working and they are logged out. You get a new temporary password to send them."
        confirmLabel="Reset password"
        onConfirm={reset}
        onCancel={closeConfirm}
      >
        {dialogError && <Callout tone="warning">{dialogError}</Callout>}
      </FormDialog>
    </>
  );
}
