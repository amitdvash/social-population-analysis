import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";

export type ProjectRole = components["schemas"]["ProjectRole"];

/** A project and my role in it; `my_role` is null for an admin who is not a member. */
export type Project = components["schemas"]["ProjectOut"];

export type Member = components["schemas"]["MemberOut"];

// The backend's largest page (shared/schemas.py MAX_PAGE_SIZE).
const PAGE_SIZE = 100;

/** Every project I can see, sorted by name; an admin sees all projects. */
export async function listProjects(): Promise<Project[]> {
  const projects: Project[] = [];
  for (let page = 1; ; page++) {
    const result = await unwrap(
      api.GET("/api/projects", { params: { query: { page, page_size: PAGE_SIZE } } }),
    );
    projects.push(...result.items);
    if (projects.length >= result.total || result.items.length === 0) return projects;
  }
}

/** I become the owner. */
export function createProject(name: string): Promise<Project> {
  return unwrap(api.POST("/api/projects", { body: { name } }));
}

/** A 403 `project_access_denied` (not a member, or no such project) or a 404 `project_not_found`. */
export function getProject(projectId: number): Promise<Project> {
  return unwrap(
    api.GET("/api/projects/{project_id}", { params: { path: { project_id: projectId } } }),
  );
}

export function listMembers(projectId: number): Promise<Member[]> {
  return unwrap(
    api.GET("/api/projects/{project_id}/members", { params: { path: { project_id: projectId } } }),
  );
}

/**
 * Owners only (403 `project_owner_required`). An email with no active account is a 404
 * `user_not_found`; one already in the project is a 409 `already_member`.
 */
export function addMember(projectId: number, email: string, role: ProjectRole): Promise<Member> {
  return unwrap(
    api.POST("/api/projects/{project_id}/members", {
      params: { path: { project_id: projectId } },
      body: { email, role },
    }),
  );
}

/** Owners only. Removing the last active owner is a 400 `last_active_owner`. */
export function removeMember(projectId: number, userId: number): Promise<void> {
  return unwrap(
    api.DELETE("/api/projects/{project_id}/members/{user_id}", {
      params: { path: { project_id: projectId, user_id: userId } },
    }),
  );
}
