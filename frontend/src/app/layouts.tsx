import Button from "@mui/material/Button";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { Suspense } from "react";
import { Link, Outlet, useLocation } from "react-router";

import {
  AppShell,
  EmptyState,
  ErrorState,
  LoadingState,
  type AppShellUser,
  type NavItem,
} from "../design-system";
import { useCurrentUser, useSession } from "../features/accounts/session";
import { UploadStatus } from "../features/datasets/components/UploadStatus";
import { countActiveRuns } from "../features/jobs/api";
import { REFRESH_MS } from "../shared/runs";
import { ApiError } from "../api/client";
import { getProject, listProjects } from "../features/projects/api";
import { ProjectContext } from "../features/projects/project";
import { NewVersionNotice } from "../features/updates/components/NewVersionNotice";
import { useEnabledFeatures } from "../shared/features";
import { useLoad } from "../shared/useLoad";
import { useProjectId } from "../shared/useProjectId";
import { ErrorBoundary } from "./ErrorBoundary";
import { ServerStatusBanner } from "./ServerStatusBanner";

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

// The menu stays usable when a page crashes, and opening another page clears the error.
// Try again reloads: rendering again can't help when the page's code failed to download.
function Page() {
  const { pathname } = useLocation();
  return (
    <ErrorBoundary
      resetKey={pathname}
      fallback={
        <ErrorState
          title="Something went wrong"
          description="This page hit an unexpected error. Try again, or open another page from the menu."
          onRetry={() => window.location.reload()}
        />
      }
    >
      <Suspense fallback={<LoadingState variant="table" />}>
        <Outlet />
      </Suspense>
    </ErrorBoundary>
  );
}

/** Pages outside a project: Projects, Settings, Admin. */
export function GlobalLayout() {
  const user = useShellUser();
  return (
    <AppShell user={user} status={<UploadStatus />}>
      <ServerStatusBanner />
      {user.isAdmin && <NewVersionNotice />}
      <Page />
    </AppShell>
  );
}

const ADMIN_TABS = [
  { label: "Users", to: "/admin" },
  { label: "Features", to: "/admin/features" },
  { label: "Version", to: "/admin/version" },
];

/** Admin's pages, with a tab for each. */
export function AdminLayout() {
  const { pathname } = useLocation();
  return (
    <>
      <Tabs value={ADMIN_TABS.find((tab) => tab.to === pathname)?.to ?? false}>
        {ADMIN_TABS.map((tab) => (
          <Tab key={tab.to} label={tab.label} value={tab.to} component={Link} to={tab.to} />
        ))}
      </Tabs>
      <Outlet />
    </>
  );
}

// A menu item that belongs to an optional feature (backend features/constants.py) shows only
// while that feature is on, ready or not.
type ProjectNavItem = NavItem & { feature?: string };

/** Pages inside a project, `/projects/:projectId/…`, with the project's left menu. */
export function ProjectLayout() {
  const projectId = useProjectId();
  const user = useShellUser();
  const projectLoad = useLoad(["project", projectId], () => getProject(projectId));
  const projectList = useLoad(["projects"], listProjects).load;
  const activeRuns = useLoad(["activeRunCount", projectId], () => countActiveRuns(projectId), {
    refreshAfter: (count) => (count > 0 ? REFRESH_MS : false),
  }).load;
  const enabledFeatures = useEnabledFeatures().load;
  const base = `/projects/${projectId}`;
  const allNavItems: ProjectNavItem[] = [
    { label: "Statistics", to: base, end: true },
    { label: "Datasets", to: `${base}/datasets` },
    { label: "Questionnaires", to: `${base}/questionnaires`, feature: "questionnaires" },
    { label: "Emotions", to: `${base}/emotions`, feature: "emotions" },
    { label: "Topics", to: `${base}/topics`, feature: "topics" },
    {
      label: "Runs",
      to: `${base}/runs`,
      badgeCount: activeRuns.state === "done" && activeRuns.data > 0 ? activeRuns.data : undefined,
    },
    { label: "Members", to: `${base}/members` },
  ];
  const navItems: NavItem[] = allNavItems.filter(
    ({ feature }) =>
      feature === undefined ||
      (enabledFeatures.state === "done" &&
        enabledFeatures.data.some((item) => item.key === feature)),
  );
  const project = projectLoad.load.state === "done" ? projectLoad.load.data : undefined;
  const projects = projectList.state === "done" ? projectList.data : [];

  return (
    <AppShell
      user={user}
      projectName={project?.name}
      projectLinks={projects.map((candidate) => ({
        label: candidate.name,
        to: `/projects/${candidate.id}`,
      }))}
      navItems={navItems}
      status={<UploadStatus />}
    >
      <ServerStatusBanner />
      {projectLoad.load.state === "loading" && <LoadingState variant="table" />}
      {projectLoad.load.state === "error" && (
        <ProjectError error={projectLoad.load.error} onRetry={projectLoad.retry} />
      )}
      {project && (
        <ProjectContext.Provider value={project}>
          <Page />
        </ProjectContext.Provider>
      )}
    </AppShell>
  );
}

// Asking again cannot fix these two, so they offer a way back instead of a retry.
function ProjectError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const code = error instanceof ApiError ? error.code : undefined;
  const backToProjects = (
    <Button variant="outlined" component={Link} to="/">
      Back to Projects
    </Button>
  );
  if (code === "project_access_denied") {
    return (
      <EmptyState
        title="No access to this project"
        description="You aren't a member of this project, or it doesn't exist. Ask a project owner to add you, or choose another project."
        action={backToProjects}
      />
    );
  }
  if (code === "project_not_found") {
    return (
      <EmptyState
        title="Project not found"
        description="This project doesn't exist. Check the address or choose another project."
        action={backToProjects}
      />
    );
  }
  return (
    <ErrorState
      description="The project didn't load. Check your connection and try again."
      onRetry={onRetry}
    />
  );
}
