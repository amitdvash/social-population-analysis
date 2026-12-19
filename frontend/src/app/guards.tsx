import Button from "@mui/material/Button";
import { Link, Navigate, Outlet, useLocation } from "react-router";

import { EmptyState, ErrorState, LoadingState } from "../design-system";
import { returnState, useCurrentUser, useSession } from "../features/accounts/session";
import { useUsableFeatures } from "../features/features/api";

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

function NoAccess({ title = "No access", description }: { title?: string; description: string }) {
  return (
    <EmptyState
      title={title}
      description={description}
      action={
        <Button variant="outlined" component={Link} to="/">
          Back to Projects
        </Button>
      }
    />
  );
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

/** Routes of an optional feature, shown only while it is on and ready. */
export function RequireFeature({ feature }: { feature: string }) {
  const { load, retry } = useUsableFeatures();

  if (load.state === "loading") return <LoadingState variant="table" />;
  if (load.state === "error") {
    return (
      <ErrorState
        description="This page didn't load. Check your connection and try again."
        onRetry={retry}
      />
    );
  }
  if (!load.data.includes(feature)) {
    return (
      <NoAccess
        title="Not available"
        description="This feature is turned off on this server, or isn't set up yet. Ask the lab admin if you need it."
      />
    );
  }
  return <Outlet />;
}
