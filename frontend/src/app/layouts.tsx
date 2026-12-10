import Button from "@mui/material/Button";
import { Suspense } from "react";
import { Link, Outlet } from "react-router";

import {
  AppShell,
  EmptyState,
  LoadingState,
  type AppShellUser,
  type NavItem,
} from "../design-system";
import { useCurrentUser, useSession } from "../features/accounts/session";
import { countActiveRuns } from "../features/jobs/api";
import { listProjects } from "../features/projects/api";
import { Loaded } from "../shared/Loaded";
import { useLoad } from "../shared/useLoad";
import { useProjectId } from "../shared/useProjectId";

// The first name, as the top bar shows it ("Omri").
const firstName = (fullName: string) => fullName.split(" ")[0];

function useShellUser(): AppShellUser {
  const user = useCurrentUser();
  const { logOut } = useSession();
  return {
    name: firstName(user.full_name),
    isAdmin: user.role === "admin",
    onLogOut: () => void logOut(),
  };
}

function Page() {
  return (
    <Suspense fallback={<LoadingState variant="table" />}>
      <Outlet />
    </Suspense>
  );
}

/** Pages outside a project: Projects, the questionnaire library, Settings, Admin. */
export function GlobalLayout() {
  return (
    <AppShell user={useShellUser()}>
      <Page />
    </AppShell>
  );
}

/** Pages inside a project, `/projects/:projectId/…`, with the project's left menu. */
export function ProjectLayout() {
  const projectId = useProjectId();
  const user = useShellUser();
  const { load, retry } = useLoad(["projects"], listProjects);
  const activeRuns = useLoad(["activeRunCount", projectId], () => countActiveRuns(projectId)).load;
  const base = `/projects/${projectId}`;
  const navItems: NavItem[] = [
    { label: "Overview", to: base, end: true },
    { label: "Datasets", to: `${base}/datasets` },
    { label: "Questionnaires", to: `${base}/questionnaires` },
    { label: "Emotions", to: `${base}/emotions` },
    { label: "Topics", to: `${base}/topics` },
    {
      label: "Runs",
      to: `${base}/runs`,
      badgeCount: activeRuns.state === "done" && activeRuns.data > 0 ? activeRuns.data : undefined,
    },
    { label: "Members", to: `${base}/members` },
  ];
  const projects = load.state === "done" ? load.data : [];
  const project = projects.find((candidate) => candidate.id === projectId);

  return (
    <AppShell
      user={user}
      projectName={project?.name}
      projectLinks={projects.map((candidate) => ({
        label: candidate.name,
        to: `/projects/${candidate.id}`,
      }))}
      navItems={navItems}
    >
      <Loaded load={load} onRetry={retry} errorMessage="The project didn't load.">
        {() =>
          project ? (
            <Page />
          ) : (
            <EmptyState
              title="Project not found"
              description="This project doesn't exist, or you aren't a member of it."
              action={
                <Button variant="outlined" component={Link} to="/">
                  Back to Projects
                </Button>
              }
            />
          )
        }
      </Loaded>
    </AppShell>
  );
}
