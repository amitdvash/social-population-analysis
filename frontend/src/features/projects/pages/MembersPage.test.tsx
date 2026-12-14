import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test } from "vitest";

import { aProfile, fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { ToastProvider } from "../../../design-system";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { useSession } from "../../accounts/session";
import { SessionProvider } from "../../accounts/SessionProvider";
import type { Member, Project } from "../api";
import { ProjectContext } from "../project";
import { MembersPage } from "./MembersPage";

const owner: Member = {
  user_id: 1,
  email: "noa.tal@example.com",
  full_name: "Noa Tal",
  role: "owner",
  is_active: true,
  added_at: "2026-10-12T09:00:00Z",
};
const member: Member = {
  ...owner,
  user_id: 4,
  email: "dana.levi@example.com",
  full_name: "Dana Levi",
  role: "member",
};
const project: Project = {
  id: 1,
  name: "Depression study",
  created_at: "2026-10-12T09:00:00Z",
  my_role: "owner",
};

// The page reads the signed-in user, so it renders once the session has loaded.
function WhenLoggedIn({ children }: { children: ReactNode }) {
  return useSession().session.status === "loggedIn" ? children : null;
}

function renderPage(
  routes: FakeRoutes,
  myRole: Project["my_role"] = "owner",
  userId = 2,
  platformRole: "admin" | "user" = "user",
) {
  const requests = fakeApi({
    "GET /api/auth/me": { status: 200, body: aProfile({ id: userId, role: platformRole }) },
    "GET /api/projects/1/members": { status: 200, body: [owner, member] },
    ...routes,
  });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <ToastProvider>
          <SessionProvider>
            <MemoryRouter initialEntries={["/projects/1/members"]}>
              <Routes>
                <Route
                  path="projects/:projectId/members"
                  element={
                    <ProjectContext.Provider value={{ ...project, my_role: myRole }}>
                      <WhenLoggedIn>
                        <MembersPage />
                      </WhenLoggedIn>
                    </ProjectContext.Provider>
                  }
                />
                <Route path="/" element={<h1>Projects</h1>} />
              </Routes>
            </MemoryRouter>
          </SessionProvider>
        </ToastProvider>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  return requests;
}

const rowOf = async (name: string) =>
  (await screen.findByRole("gridcell", { name })).closest("[role=row]") as HTMLElement;

const apiError = (status: number, code: string) => ({
  status,
  body: { code, message: "Server wording." },
});

async function addByEmail(email: string) {
  await userEvent.click(await screen.findByRole("button", { name: "Add member" }));
  const dialog = await screen.findByRole("dialog", { name: "Add member" });
  await userEvent.type(within(dialog).getByLabelText("Email"), email);
  await userEvent.click(within(dialog).getByRole("button", { name: "Add member" }));
  return dialog;
}

test("an owner sees the members with their role and date, and can add and remove", async () => {
  renderPage({});

  const ownerRow = await rowOf("Noa Tal");
  expect(within(ownerRow).getByText("Owner")).toBeTruthy();
  const memberRow = await rowOf("Dana Levi");
  expect(within(memberRow).getByText("12 Oct 2026")).toBeTruthy();
  expect(within(memberRow).getByRole("button", { name: "Remove" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Add member" })).toBeTruthy();
});

test("a member sees the list without add and remove", async () => {
  renderPage({}, "member");

  await rowOf("Dana Levi");
  expect(screen.queryByRole("button", { name: "Add member" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Remove" })).toBeNull();
});

test("an admin who is not a member can add and remove members", async () => {
  renderPage({}, null, 9, "admin");

  const memberRow = await rowOf("Dana Levi");
  expect(within(memberRow).getByRole("button", { name: "Remove" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Add member" })).toBeTruthy();
});

test("Add member sends the email and the chosen role, then reloads the list", async () => {
  const requests = renderPage({
    "POST /api/projects/1/members": {
      status: 201,
      body: { ...member, user_id: 5, email: "yoav.c@example.com", role: "owner" },
    },
  });
  await rowOf("Noa Tal");

  await userEvent.click(screen.getByRole("button", { name: "Add member" }));
  const dialog = await screen.findByRole("dialog", { name: "Add member" });
  await userEvent.type(within(dialog).getByLabelText("Email"), " yoav.c@example.com ");
  await userEvent.click(within(dialog).getByRole("combobox", { name: "Role" }));
  await userEvent.click(screen.getByRole("option", { name: "Owner" }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Add member" }));

  await screen.findByRole("gridcell", { name: "Noa Tal" });
  const post = requests.find((request) => request.method === "POST");
  expect(await post?.json()).toEqual({ email: "yoav.c@example.com", role: "owner" });
  expect(
    requests.filter((request) => request.method === "GET" && request.url.endsWith("members")),
  ).toHaveLength(2);
});

test("the role defaults to Member", async () => {
  const requests = renderPage({
    "POST /api/projects/1/members": { status: 201, body: member },
  });
  await rowOf("Noa Tal");

  await addByEmail("dana.levi@example.com");

  await screen.findByRole("gridcell", { name: "Noa Tal" });
  const post = requests.find((request) => request.method === "POST");
  expect(await post?.json()).toEqual({ email: "dana.levi@example.com", role: "member" });
});

test.each([
  [
    404,
    "user_not_found",
    "No active user has this email. Check the spelling, or ask an admin to create the account.",
  ],
  [409, "already_member", "This user is already in the project."],
  [403, "project_owner_required", "Only a project owner can add or remove members."],
])(
  "adding: %s %s is explained in plain words and the dialog stays open",
  async (status, code, text) => {
    renderPage({ "POST /api/projects/1/members": apiError(status, code) });

    const dialog = await addByEmail("someone@example.com");

    expect(await within(dialog).findByText(text)).toBeTruthy();
  },
);

test("Remove asks first, then removes the member and reloads", async () => {
  const requests = renderPage({ "DELETE /api/projects/1/members/4": { status: 204 } });

  await userEvent.click(within(await rowOf("Dana Levi")).getByRole("button", { name: "Remove" }));
  const dialog = screen.getByRole("dialog", { name: "Remove Dana Levi?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Remove member" }));

  await screen.findByRole("gridcell", { name: "Noa Tal" });
  expect(requests.map((request) => request.method)).toContain("DELETE");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("removing the last active owner is explained and the member stays", async () => {
  renderPage({ "DELETE /api/projects/1/members/1": apiError(400, "last_active_owner") });

  await userEvent.click(within(await rowOf("Noa Tal")).getByRole("button", { name: "Remove" }));
  const dialog = screen.getByRole("dialog", { name: "Remove Noa Tal?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Remove member" }));

  expect(
    await within(dialog).findByText(
      "A project needs at least one active owner. Add another owner before removing this one.",
    ),
  ).toBeTruthy();
});

test("an owner who removes themselves leaves the project", async () => {
  const me: Member = { ...member, user_id: 2, full_name: "Omri Hershkovich", role: "owner" };
  renderPage(
    {
      "GET /api/projects/1/members": { status: 200, body: [owner, me] },
      "DELETE /api/projects/1/members/2": { status: 204 },
    },
    "owner",
    2,
  );

  await userEvent.click(
    within(await rowOf("Omri Hershkovich")).getByRole("button", { name: "Remove" }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Remove member" }));

  expect(await screen.findByRole("heading", { name: "Projects" })).toBeTruthy();
});
