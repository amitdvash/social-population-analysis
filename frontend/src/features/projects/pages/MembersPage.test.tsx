import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { addMember, listAddableUsers, listMembers, removeMember, type Member } from "../api";
import { MembersPage } from "./MembersPage";

vi.mock("../api");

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

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/members"]}>
          <Routes>
            <Route path="projects/:projectId/members" element={<MembersPage />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const rowOf = async (name: string) =>
  (await screen.findByRole("gridcell", { name })).closest("[role=row]") as HTMLElement;

beforeEach(() => {
  vi.mocked(listMembers).mockReset().mockResolvedValue([owner, member]);
  vi.mocked(listAddableUsers)
    .mockReset()
    .mockResolvedValue([{ id: 5, full_name: "Yoav Cohen", email: "yoav.c@example.com" }]);
  vi.mocked(addMember).mockReset();
  vi.mocked(removeMember).mockReset();
});

test("lists members with their role and when they were added; the owner can't be removed", async () => {
  renderPage();

  const ownerRow = await rowOf("Noa Tal");
  expect(within(ownerRow).getByText("Owner")).toBeTruthy();
  expect(within(ownerRow).queryByRole("button", { name: "Remove" })).toBeNull();
  const memberRow = await rowOf("Dana Levi");
  expect(within(memberRow).getByText("12 Oct 2026")).toBeTruthy();
  expect(within(memberRow).getByRole("button", { name: "Remove" })).toBeTruthy();
});

test("Add member adds the chosen user by email and reloads the list", async () => {
  renderPage();
  await rowOf("Noa Tal");

  await userEvent.click(screen.getByRole("button", { name: "Add member" }));
  const dialog = await screen.findByRole("dialog", { name: "Add member" });
  await userEvent.click(within(dialog).getByRole("combobox", { name: "User" }));
  await userEvent.click(screen.getByRole("option", { name: "Yoav Cohen · yoav.c@example.com" }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Add member" }));

  expect(addMember).toHaveBeenCalledWith(1, "yoav.c@example.com");
  expect(listMembers).toHaveBeenCalledTimes(2);
});

test("Remove asks first, then removes the member", async () => {
  renderPage();

  await userEvent.click(within(await rowOf("Dana Levi")).getByRole("button", { name: "Remove" }));
  const dialog = screen.getByRole("dialog", { name: "Remove Dana Levi?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Remove member" }));

  expect(removeMember).toHaveBeenCalledWith(1, 4);
});
