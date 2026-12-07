import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Navigate, useLocation } from "react-router";

import { ApiError } from "../../../api/client";
import { LoadingState, TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { AuthCard } from "../components/AuthCard";
import { returnPath, useSession } from "../session";

function failureMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "Couldn't reach the server. Check your connection and try again.";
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
        </Box>
        <Button type="submit" variant="contained" fullWidth loading={isLoggingIn}>
          Log in
        </Button>
      </Box>
      <Typography variant="small" sx={{ color: "text.secondary", textAlign: "center" }}>
        No account, or forgot your password? Ask the lab admin. There is no self sign-up.
      </Typography>
    </AuthCard>
  );
}
