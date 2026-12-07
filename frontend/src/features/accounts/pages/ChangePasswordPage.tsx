import Button from "@mui/material/Button";
import { Navigate, useLocation } from "react-router";

import { AuthCard } from "../components/AuthCard";
import { ChangePasswordForm } from "../components/ChangePasswordForm";
import { returnPath, useCurrentUser, useSession } from "../session";

/**
 * The first password change after logging in with a temporary password. The route guard
 * sends the user here from every other page until it is done.
 */
export function ChangePasswordPage() {
  const user = useCurrentUser();
  const { logOut } = useSession();
  const location = useLocation();

  if (!user.must_change_password) return <Navigate to={returnPath(location)} replace />;

  return (
    <AuthCard
      title="Choose a new password"
      description="You logged in with a temporary password. Choose your own to continue."
    >
      <ChangePasswordForm fullWidthButton />
      <Button variant="text" color="inherit" onClick={() => void logOut()}>
        Log out
      </Button>
    </AuthCard>
  );
}
