import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";

import {
  CellBox,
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
  listUsers,
  resetPassword,
  setUserActive,
  type Profile,
  type UserAccount,
} from "../api";

// Fits the row's text buttons.
const ROW_HEIGHT = 53;
// Enough to catch a typo, not a full address check: the server validates and the user
// confirms the address by logging in.
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type TemporaryPassword = { userName: string; password: string };

/** Admin › Users: create accounts, reset passwords, deactivate and reactivate. */
export function UsersPage() {
  const { load, retry } = useLoad(["users"], listUsers);
  const reloadAfterChange = useReloadAfterChange();
  const [isCreating, setIsCreating] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Profile["role"]>("user");
  const [createError, setCreateError] = useState<string | undefined>();
  const [temporary, setTemporary] = useState<TemporaryPassword | null>(null);
  const [deactivating, setDeactivating] = useState<UserAccount | null>(null);

  const emailError =
    email !== "" && !EMAIL_PATTERN.test(email.trim()) ? "Enter an email address." : createError;

  function closeCreate() {
    setIsCreating(false);
    setFullName("");
    setEmail("");
    setRole("user");
    setCreateError(undefined);
  }

  async function create() {
    try {
      const created = await createUser(fullName, email, role);
      closeCreate();
      setTemporary({ userName: created.user.full_name, password: created.temporary_password });
      await reloadAfterChange();
    } catch {
      setCreateError("This email already has an account.");
    }
  }

  async function reset(user: UserAccount) {
    setTemporary({ userName: user.full_name, password: await resetPassword(user.id) });
  }

  async function reactivate(user: UserAccount) {
    await setUserActive(user.id, true);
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
      valueFormatter: (value: Profile["role"]) => (value === "admin" ? "Admin" : "User"),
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
      width: 280,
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
            {row.is_active && (
              <Button variant="text" onClick={() => reset(row)}>
                Reset password
              </Button>
            )}
            {/* Only user accounts can be deactivated here, so the lab can't lose its last admin. */}
            {row.is_active && row.role === "user" && (
              <Button variant="text" onClick={() => setDeactivating(row)}>
                Deactivate
              </Button>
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
          <Button variant="contained" onClick={() => setIsCreating(true)}>
            Create user
          </Button>
        }
      />
      <Loaded load={load} onRetry={retry} errorMessage="The users didn't load.">
        {(users) => <DataTable rows={users} columns={columns} rowHeight={ROW_HEIGHT} />}
      </Loaded>
      <FormDialog
        open={isCreating}
        title="Create user"
        confirmLabel="Create user"
        confirmDisabled={fullName.trim() === "" || email.trim() === "" || Boolean(emailError)}
        onConfirm={create}
        onCancel={closeCreate}
      >
        <TextInputField
          label="Full name"
          placeholder="e.g. Dana Levi"
          maxLength={100}
          value={fullName}
          onChange={setFullName}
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
            setCreateError(undefined);
          }}
        />
        <SelectField
          label="Role"
          helperText="Admins can create users and see every project."
          value={role}
          onChange={(value) => setRole(value as Profile["role"])}
          options={[
            { value: "user", label: "User" },
            { value: "admin", label: "Admin" },
          ]}
        />
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          A temporary password is shown once after the user is created. Send it to the user; they
          change it at first login.
        </Typography>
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
        onConfirm={async () => {
          if (deactivating) await setUserActive(deactivating.id, false);
          setDeactivating(null);
          await reloadAfterChange();
        }}
        onCancel={() => setDeactivating(null)}
      />
    </>
  );
}
