import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useNavigate } from "react-router";

import { TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { logIn } from "../api";

const CARD_WIDTH = 420;

/** The only page outside the app shell: email and password, then the projects list. */
export function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isLoggingIn, setIsLoggingIn] = useState(false);
  const [hasFailed, setHasFailed] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setIsLoggingIn(true);
    setHasFailed(false);
    try {
      await logIn(email, password);
      navigate("/");
    } catch {
      setHasFailed(true);
      setIsLoggingIn(false);
    }
  }

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        bgcolor: tokens.color.tableHeader,
      }}
    >
      <Box
        component="form"
        onSubmit={submit}
        noValidate
        sx={{
          width: CARD_WIDTH,
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.lg,
          p: tokens.space.xl,
          border: 1,
          borderColor: tokens.color.surfaceSecondary,
          borderRadius: tokens.radius.lg,
          bgcolor: "background.paper",
          boxShadow: tokens.shadow.raised,
        }}
      >
        <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
          <Box
            aria-hidden
            sx={{
              width: tokens.space.lg,
              height: tokens.space.lg,
              borderRadius: tokens.radius.sm,
              bgcolor: "primary.main",
            }}
          />
          <Typography variant="sectionTitle" component="span">
            Population Analysis
          </Typography>
        </Box>
        <Box>
          <Typography variant="pageTitle">Log in</Typography>
          <Typography variant="body" sx={{ color: "text.secondary", mt: tokens.space.xs }}>
            Use the account the lab admin created for you.
          </Typography>
        </Box>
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
            error={hasFailed ? "Email or password is wrong. Check both and try again." : undefined}
          />
        </Box>
        <Button type="submit" variant="contained" fullWidth disabled={isLoggingIn}>
          Log in
        </Button>
        <Typography variant="small" sx={{ color: "text.secondary", textAlign: "center" }}>
          No account, or forgot your password? Ask the lab admin. There is no self sign-up.
        </Typography>
      </Box>
    </Box>
  );
}
