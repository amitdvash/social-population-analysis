export type ProjectRole = "owner" | "member";

/**
 * One project in the list. The fields up to `my_role` are the backend's ProjectOut; the
 * owner, counts and last activity are what the Figma list shows and GET /api/projects
 * doesn't return yet.
 */
export type ProjectSummary = {
  id: number;
  name: string;
  /** ISO 8601 date and time, with a timezone. */
  created_at: string;
  /** null for an admin who is not a member. */
  my_role: ProjectRole | null;
  owner_name: string;
  member_count: number;
  dataset_count: number;
  /** ISO 8601 date and time, with a timezone. */
  last_activity_at: string;
};

/** A project member, as GET /api/projects/{id}/members returns it (MemberOut). */
export type Member = {
  user_id: number;
  email: string;
  full_name: string;
  role: ProjectRole;
  is_active: boolean;
  /** ISO 8601 date and time, with a timezone. */
  added_at: string;
};

export type RunStatus = "queued" | "running" | "done" | "doneWithSkipped" | "failed";

/** What the project's Overview shows; there is no single endpoint for it yet. */
export type ProjectOverview = {
  project: ProjectSummary;
  author_count: number;
  run_count: number;
  running_count: number;
  questionnaires_used: string[];
  recent_runs: { id: number; name: string; status: RunStatus; started_at: string }[];
  datasets: { id: number; name: string; authors: number; posts: number }[];
};

/** Someone with an account, who can be added to a project. */
export type User = { id: number; full_name: string; email: string };

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString();

let mockProjects: ProjectSummary[] = [
  {
    id: 1,
    name: "Depression study",
    created_at: "2026-10-12T09:00:00Z",
    my_role: "member",
    owner_name: "Noa Tal",
    member_count: 4,
    dataset_count: 2,
    last_activity_at: hoursAgo(2),
  },
  {
    id: 2,
    name: "COVID-19 healthcare workers",
    created_at: "2026-09-02T09:00:00Z",
    my_role: "member",
    owner_name: "Noa Tal",
    member_count: 3,
    dataset_count: 1,
    last_activity_at: hoursAgo(26),
  },
  {
    id: 3,
    name: "Wildfire firefighters",
    created_at: "2026-11-20T09:00:00Z",
    my_role: "owner",
    owner_name: "Omri Hershkovich",
    member_count: 2,
    dataset_count: 0,
    last_activity_at: "2026-11-28T15:00:00Z",
  },
];

let mockMembers: Member[] = [
  {
    user_id: 1,
    email: "noa.tal@example.com",
    full_name: "Noa Tal",
    role: "owner",
    is_active: true,
    added_at: "2026-10-12T09:00:00Z",
  },
  {
    user_id: 2,
    email: "omri.h@example.com",
    full_name: "Omri Hershkovich",
    role: "member",
    is_active: true,
    added_at: "2026-10-12T09:00:00Z",
  },
  {
    user_id: 3,
    email: "amit.d@example.com",
    full_name: "Amit Dvash",
    role: "member",
    is_active: true,
    added_at: "2026-10-14T09:00:00Z",
  },
  {
    user_id: 4,
    email: "dana.levi@example.com",
    full_name: "Dana Levi",
    role: "member",
    is_active: true,
    added_at: "2026-12-02T09:00:00Z",
  },
];

const MOCK_USERS: User[] = [
  ...mockMembers.map(({ user_id, full_name, email }) => ({ id: user_id, full_name, email })),
  { id: 5, full_name: "Yoav Cohen", email: "yoav.c@example.com" },
  { id: 6, full_name: "Tamar Tsur", email: "tamar.t@example.com" },
];

function findProject(projectId: number): ProjectSummary {
  const project = mockProjects.find((candidate) => candidate.id === projectId);
  if (!project) throw new Error("404");
  return project;
}

// Mocks of the projects endpoints (backend projects/router.py), until the frontend calls
// the real API (#55). Changes last until the page reloads.
export async function listProjects(): Promise<ProjectSummary[]> {
  return mockProjects;
}

export async function createProject(name: string): Promise<ProjectSummary> {
  const now = new Date().toISOString();
  const project: ProjectSummary = {
    id: Math.max(...mockProjects.map((candidate) => candidate.id)) + 1,
    name: name.trim(),
    created_at: now,
    my_role: "owner",
    owner_name: "Omri Hershkovich",
    member_count: 1,
    dataset_count: 0,
    last_activity_at: now,
  };
  mockProjects = [...mockProjects, project];
  return project;
}

export async function getProject(projectId: number): Promise<ProjectSummary> {
  return findProject(projectId);
}

export async function getProjectOverview(projectId: number): Promise<ProjectOverview> {
  return {
    project: findProject(projectId),
    author_count: 14408,
    run_count: 9,
    running_count: 2,
    questionnaires_used: ["PHQ-9", "GAD-7", "PSS-10"],
    recent_runs: [
      { id: 14, name: "PHQ-9 questionnaire", status: "running", started_at: hoursAgo(1) },
      { id: 15, name: "Emotion analysis", status: "queued", started_at: hoursAgo(1) },
      { id: 12, name: "GAD-7 questionnaire", status: "failed", started_at: hoursAgo(26) },
      { id: 9, name: "Topic modeling", status: "done", started_at: "2026-12-01T10:00:00Z" },
    ],
    datasets: [
      { id: 2, name: "covid_healthcare_workers", authors: 4120, posts: 812430 },
      { id: 1, name: "pandora_v1", authors: 10288, posts: 3104552 },
    ],
  };
}

export async function listMembers(projectId: number): Promise<Member[]> {
  findProject(projectId);
  return mockMembers;
}

/** The people with an account who aren't in the project yet. */
export async function listAddableUsers(projectId: number): Promise<User[]> {
  findProject(projectId);
  return MOCK_USERS.filter((user) => !mockMembers.some((member) => member.user_id === user.id));
}

/** The real endpoint takes the user's email (AddMemberIn). */
export async function addMember(projectId: number, email: string): Promise<Member> {
  findProject(projectId);
  const user = MOCK_USERS.find((candidate) => candidate.email === email);
  if (!user) throw new Error("404");
  const member: Member = {
    user_id: user.id,
    email: user.email,
    full_name: user.full_name,
    role: "member",
    is_active: true,
    added_at: new Date().toISOString(),
  };
  mockMembers = [...mockMembers, member];
  return member;
}

export async function removeMember(projectId: number, userId: number): Promise<void> {
  findProject(projectId);
  mockMembers = mockMembers.filter((member) => member.user_id !== userId);
}
