import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { ApiError } from "../../../api/client";
import { Callout, TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { CONNECTION_FAILURE_MESSAGE, PASSWORD_MAX_LENGTH } from "../api";
import { useSession } from "../session";
import { newPasswordErrors } from "../password";
import { NewPasswordFields } from "./NewPasswordFields";

type ChangePasswordFormProps = {
  /** The button fills the width, as on the cards outside the app shell. */
  fullWidthButton?: boolean;
};

type Failure = { code: string; message: string };

const CONNECTION_FAILURE: Failure = {
  code: "connection",
  message: CONNECTION_FAILURE_MESSAGE,
};

/** Current, new and repeated password; used by Settings and by the first password change. */
export function ChangePasswordForm({ fullWidthButton = false }: ChangePasswordFormProps) {
  const { changePassword } = useSession();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [failure, setFailure] = useState<Failure | null>(null);
  const [isSaved, setIsSaved] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const failureFor = (code: string) => (failure?.code === code ? failure.message : undefined);
  const { valueError: nextError, repeatError } = newPasswordErrors(
    next,
    repeat,
    failureFor("invalid_password"),
  );
  const otherFailure =
    failure && failure.code !== "wrong_password" && failure.code !== "invalid_password"
      ? failure.message
      : undefined;
  const canSave = current !== "" && next !== "" && repeat !== "" && !nextError && !repeatError;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setIsSaving(true);
    setIsSaved(false);
    setFailure(null);
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setRepeat("");
      setIsSaved(true);
    } catch (error) {
      setFailure(error instanceof ApiError ? error : CONNECTION_FAILURE);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Box
      component="form"
      onSubmit={save}
      noValidate
      sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}
    >
      <TextInputField
        label="Current password"
        type="password"
        autoComplete="current-password"
        maxLength={PASSWORD_MAX_LENGTH}
        value={current}
        onChange={setCurrent}
        error={failureFor("wrong_password")}
      />
      <NewPasswordFields
        value={next}
        onChange={setNext}
        repeat={repeat}
        onRepeatChange={setRepeat}
        serverError={failureFor("invalid_password")}
      />
      {otherFailure && (
        <Typography role="alert" variant="small" sx={{ color: "error.main" }}>
          {otherFailure}
        </Typography>
      )}
      {isSaved && <Callout tone="success">Your password is changed.</Callout>}
      <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
        <Button
          type="submit"
          variant="contained"
          fullWidth={fullWidthButton}
          disabled={!canSave}
          loading={isSaving}
        >
          Change password
        </Button>
      </Box>
    </Box>
  );
}
