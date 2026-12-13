import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link } from "react-router";

import { ApiError } from "../../../api/client";
import { Callout, LoadingState, TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { useLoad } from "../../../shared/useLoad";
import { CONNECTION_FAILURE_MESSAGE, getAuthOptions, requestPasswordReset } from "../api";
import { AuthCard } from "../components/AuthCard";

const backToLogin = (
  <Button variant="text" color="inherit" component={Link} to="/login">
    Back to log in
  </Button>
);

/** Asks for the account's email and sends a reset link; never says whether the email exists. */
export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [isSent, setIsSent] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const options = useLoad(["authOptions"], getAuthOptions).load;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setIsSending(true);
    setFailure(null);
    try {
      await requestPasswordReset(email);
      setIsSent(true);
    } catch (error) {
      setFailure(error instanceof ApiError ? error.message : CONNECTION_FAILURE_MESSAGE);
    } finally {
      setIsSending(false);
    }
  }

  if (options.state === "loading") return <LoadingState />;
  // Opened directly while email is off: no form, since no email would ever arrive.
  if (options.state === "done" && !options.data.password_reset_enabled) {
    return (
      <AuthCard
        title="Forgot your password?"
        description="Password reset by email isn't set up. Ask the lab admin to reset your password."
      >
        {backToLogin}
      </AuthCard>
    );
  }

  if (isSent) {
    return (
      <AuthCard title="Check your email" description="The link works once, for 1 hour.">
        <Callout tone="success">
          If {email.trim()} belongs to an account, we sent it a link to choose a new password. If
          nothing arrives in a few minutes, check the spam folder, or ask the lab admin.
        </Callout>
        {backToLogin}
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Forgot your password?"
      description="Enter the email of your account, and we'll email you a link to choose a new password."
    >
      <Box
        component="form"
        onSubmit={submit}
        noValidate
        sx={{ display: "flex", flexDirection: "column", gap: tokens.space.lg }}
      >
        <TextInputField
          label="Email"
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          value={email}
          onChange={setEmail}
        />
        {failure && (
          <Typography role="alert" variant="small" sx={{ color: "error.main" }}>
            {failure}
          </Typography>
        )}
        <Button
          type="submit"
          variant="contained"
          fullWidth
          disabled={email.trim() === ""}
          loading={isSending}
        >
          Send reset link
        </Button>
      </Box>
      {backToLogin}
    </AuthCard>
  );
}
