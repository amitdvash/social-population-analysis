import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { ApiError } from "../../../api/client";
import { tokens } from "../../../design-system/theme";
import { CONNECTION_FAILURE_MESSAGE, resetPasswordWithLink } from "../api";
import { AuthCard } from "../components/AuthCard";
import { NewPasswordFields } from "../components/NewPasswordFields";
import { newPasswordErrors } from "../password";

/** The navigation state that makes the login page say the password was reset. */
export type PasswordResetState = { passwordReset: true };

function InvalidLink() {
  return (
    <AuthCard
      title="This link doesn't work"
      description="The link is invalid or has expired. A link works once, for 1 hour, and only the newest one you requested."
    >
      <Button variant="contained" fullWidth component={Link} to="/forgot-password">
        Request a new link
      </Button>
      <Button variant="text" color="inherit" component={Link} to="/login">
        Back to log in
      </Button>
    </AuthCard>
  );
}

/** Opened from the emailed link, `/reset-password#token=…`: choose a new password. */
export function ResetPasswordPage() {
  const location = useLocation();
  const navigate = useNavigate();
  // Read once, before the effect below clears it from the address bar and the history.
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get("token"));
  useEffect(() => {
    if (location.hash) navigate(location.pathname, { replace: true });
  }, [location.hash, location.pathname, navigate]);
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [failure, setFailure] = useState<{ code: string; message: string } | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const passwordFailure = failure?.code === "invalid_password" ? failure.message : undefined;
  const { valueError, repeatError } = newPasswordErrors(next, repeat, passwordFailure);
  const canSave = next !== "" && repeat !== "" && !valueError && !repeatError;

  if (!token || failure?.code === "invalid_reset_link") return <InvalidLink />;

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsSaving(true);
    setFailure(null);
    try {
      await resetPasswordWithLink(token, next);
      const state: PasswordResetState = { passwordReset: true };
      navigate("/login", { replace: true, state });
    } catch (error) {
      setFailure(
        error instanceof ApiError
          ? error
          : { code: "connection", message: CONNECTION_FAILURE_MESSAGE },
      );
      setIsSaving(false);
    }
  };

  return (
    <AuthCard
      title="Choose a new password"
      description="After this, you are logged out on every device and log in with the new password."
    >
      <Box
        component="form"
        onSubmit={save}
        noValidate
        sx={{ display: "flex", flexDirection: "column", gap: tokens.space.lg }}
      >
        <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
          <NewPasswordFields
            value={next}
            onChange={(value) => {
              setNext(value);
              setFailure(null);
            }}
            repeat={repeat}
            onRepeatChange={setRepeat}
            serverError={passwordFailure}
          />
        </Box>
        {failure && !passwordFailure && (
          <Typography role="alert" variant="small" sx={{ color: "error.main" }}>
            {failure.message}
          </Typography>
        )}
        <Button type="submit" variant="contained" fullWidth disabled={!canSave} loading={isSaving}>
          Set new password
        </Button>
      </Box>
    </AuthCard>
  );
}
