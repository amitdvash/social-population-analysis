import { Suspense } from "react";
import { Outlet } from "react-router";

import {
  AppShell,
  ErrorState,
  LoadingState,
  type AppShellUser,
  type NavItem,
} from "../design-system";
import { useCurrentUser, useSession } from "../features/accounts/session";
import { countActiveRuns } from "../features/jobs/api";
import { ApiError } from "../api/client";
import { getProject, listProjects } from "../features/projects/api";
import { ProjectContext } from "../features/projects/project";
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
  const projectLoad = useLoad(() => getProject(projectId), String(projectId));
  const projectList = useLoad(listProjects).load;
  const activeRuns = useLoad(() => countActiveRuns(projectId), String(projectId)).load;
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
    >
      {projectLoad.load.state === "loading" && <LoadingState variant="table" />}
      {projectLoad.load.state === "error" && (
        <ErrorState {...projectErrorText(projectLoad.load.error)} onRetry={projectLoad.retry} />
      )}
      {project && (
        <ProjectContext.Provider value={project}>
          <Page />
        </ProjectContext.Provider>
      )}
    </AppShell>
  );
}

function projectErrorText(error: unknown): { title?: string; description: string } {
  if (error instanceof ApiError && error.code === "project_access_denied") {
    return {
      title: "No access to this project",
      description:
        "You aren't a member of this project, or it doesn't exist. Ask a project owner to add you, or choose another project.",
    };
  }
  if (error instanceof ApiError && error.code === "project_not_found") {
    return {
      title: "Project not found",
      description: "This project doesn't exist. Check the address or choose another project.",
    };
  }
  return { description: "The project didn't load. Check your connection and try again." };
}
