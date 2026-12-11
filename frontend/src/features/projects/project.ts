import { createContext, useContext } from "react";

import type { Project, ProjectRole } from "./api";

export const ProjectContext = createContext<Project | null>(null);

/** The project in the URL, loaded by the project layout. */
export function useProject(): Project {
  const project = useContext(ProjectContext);
  if (!project) throw new Error("useProject is used outside a project");
  return project;
}

export const ROLE_LABELS: Record<ProjectRole, string> = {
  owner: "Owner",
  member: "Member",
};

/** An admin who is not a member has no role. */
export const roleLabel = (role: Project["my_role"]) => (role ? ROLE_LABELS[role] : "No role");
