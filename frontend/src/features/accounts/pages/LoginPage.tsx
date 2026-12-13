import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link, Navigate, useLocation } from "react-router";

import { ApiError } from "../../../api/client";
import { Callout, LoadingState, TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { useLoad } from "../../../shared/useLoad";
import { CONNECTION_FAILURE_MESSAGE, getAuthOptions } from "../api";
import { AuthCard } from "../components/AuthCard";
import { returnPath, useSession } from "../session";
import type { PasswordResetState } from "./ResetPasswordPage";

function failureMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return CONNECTION_FAILURE_MESSAGE;
  }
  return error.code === "invalid_credentials"
    ? "Email or password is wrong. Check both and try again."
    : error.message;
}

/** Email and password, then back to the page the user was sent away from. */
export function LoginPage() {
  const { session, logIn } = useSession();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isLoggingIn, setIsLoggingIn] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const options = useLoad(["authOptions"], getAuthOptions).load;
  // Shown only when the API says reset emails go out; hidden while loading or on an error.
  const passwordResetEnabled = options.state === "done" && options.data.password_reset_enabled;
  const wasPasswordReset = (location.state as PasswordResetState | null)?.passwordReset === true;

  if (session.status === "loading") return <LoadingState />;
  if (session.status === "loggedIn") return <Navigate to={returnPath(location)} replace />;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setIsLoggingIn(true);
    setFailure(null);
    try {
      await logIn(email, password);
    } catch (error) {
      setFailure(failureMessage(error));
      setIsLoggingIn(false);
    }
  }

  return (
    <AuthCard title="Log in" description="Use the account the lab admin created for you.">
      {wasPasswordReset && (
        <Callout tone="success">Your password is changed. Log in with the new one.</Callout>
      )}
      <Box
        component="form"
        onSubmit={submit}
        noValidate
        sx={{ display: "flex", flexDirection: "column", gap: tokens.space.lg }}
      >
        <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
          <TextInputField
            label="Email"
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            value={email}
            onChange={setEmail}
          />
          <TextInputField
            label="Password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={setPassword}
            error={failure ?? undefined}
          />
          {passwordResetEnabled ? (
            <Typography
              variant="small"
              component={Link}
              to="/forgot-password"
              sx={{ alignSelf: "flex-end", color: "text.secondary" }}
            >
              Forgot your password?
            </Typography>
          ) : (
            // Keeps the line's height, so the form does not move when the link appears.
            <Typography variant="small" aria-hidden>
              &nbsp;
            </Typography>
          )}
        </Box>
        <Button type="submit" variant="contained" fullWidth loading={isLoggingIn}>
          Log in
        </Button>
      </Box>
      <Typography variant="small" sx={{ color: "text.secondary", textAlign: "center" }}>
        No account? Ask the lab admin. There is no self sign-up.
      </Typography>
    </AuthCard>
  );
}
