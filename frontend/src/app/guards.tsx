import { Navigate, Outlet, useLocation } from "react-router";

import { ErrorState, LoadingState } from "../design-system";
import { returnState, useCurrentUser, useSession } from "../features/accounts/session";
import { NoAccess } from "../shared/NoAccess";

/** Routes for a logged-in user; anyone else goes to the login page and comes back after. */
export function RequireSession() {
  const { session, retry } = useSession();
  const location = useLocation();

  if (session.status === "loading") return <LoadingState />;
  if (session.status === "error") {
    return (
      <ErrorState
        title="Couldn't check your login"
        description="The server didn't answer. Check your connection and try again."
        onRetry={retry}
      />
    );
  }
  if (session.status === "loggedOut") {
    // After Logout the next login starts at the projects list, not the last page.
    return <Navigate to="/login" replace state={session.byUser ? null : returnState(location)} />;
  }
  return <Outlet />;
}

/** Routes that wait until a temporary password has been replaced. */
export function RequirePasswordChanged() {
  const user = useCurrentUser();
  const location = useLocation();

  if (user.must_change_password) {
    return <Navigate to="/change-password" replace state={returnState(location)} />;
  }
  return <Outlet />;
}

export function RequireAdmin() {
  const user = useCurrentUser();

  if (user.role !== "admin") {
    return (
      <NoAccess description="Only an admin can open this page. Ask the lab admin if you need access." />
    );
  }
  return <Outlet />;
}
