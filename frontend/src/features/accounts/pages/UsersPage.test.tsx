import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import * as api from "../api";
import { UsersPage } from "./UsersPage";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    listUsers: vi.fn(),
    createUser: vi.fn(),
    resetPassword: vi.fn(),
    setUserActive: vi.fn(),
  };
});

const dana: api.UserAccount = {
  id: 4,
  full_name: "Dana Levi",
  email: "dana.levi@example.com",
  role: "user",
  is_active: true,
  last_login_at: "2026-12-02T10:00:00Z",
};
const amit: api.UserAccount = { ...dana, id: 3, full_name: "Amit Dvash", role: "admin" };
const yoav: api.UserAccount = { ...dana, id: 5, full_name: "Yoav Cohen", is_active: false };

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <UsersPage />
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const rowOf = async (name: string) =>
  (await screen.findByRole("gridcell", { name })).closest("[role=row]") as HTMLElement;

beforeEach(() => {
  vi.mocked(api.listUsers).mockReset().mockResolvedValue([dana, amit, yoav]);
  vi.mocked(api.createUser).mockReset();
  vi.mocked(api.resetPassword).mockReset().mockResolvedValue("Temp-Pass-123");
  vi.mocked(api.setUserActive).mockReset();
});

test("each user's actions follow their role and status", async () => {
  renderPage();

  const danaRow = await rowOf("Dana Levi");
  expect(within(danaRow).getByText("Active")).toBeTruthy();
  expect(within(danaRow).getByRole("button", { name: "Deactivate" })).toBeTruthy();
  expect(
    within(await rowOf("Amit Dvash")).queryByRole("button", { name: "Deactivate" }),
  ).toBeNull();
  const yoavRow = await rowOf("Yoav Cohen");
  expect(within(yoavRow).getByText("Deactivated")).toBeTruthy();
  expect(within(yoavRow).getByRole("button", { name: "Reactivate" })).toBeTruthy();
});

test("Create user shows the temporary password once", async () => {
  vi.mocked(api.createUser).mockResolvedValue({
    user: { ...dana, id: 9, full_name: "Tamar Tsur", email: "tamar.t@example.com" },
    temporary_password: "Temp-Pass-999",
  });
  renderPage();
  await rowOf("Dana Levi");

  await userEvent.click(screen.getByRole("button", { name: "Create user" }));
  const dialog = screen.getByRole("dialog", { name: "Create user" });
  await userEvent.type(within(dialog).getByLabelText("Full name"), "Tamar Tsur");
  await userEvent.type(within(dialog).getByLabelText("Email"), "tamar.t@example.com");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create user" }));

  expect(api.createUser).toHaveBeenCalledWith("Tamar Tsur", "tamar.t@example.com", "user");
  const shown = await screen.findByRole("dialog", { name: "Temporary password" });
  expect(within(shown).getByText("Temp-Pass-999")).toBeTruthy();
});

test("an email that already has an account says so", async () => {
  vi.mocked(api.createUser).mockRejectedValue(new Error("409"));
  renderPage();
  await rowOf("Dana Levi");

  await userEvent.click(screen.getByRole("button", { name: "Create user" }));
  const dialog = screen.getByRole("dialog", { name: "Create user" });
  await userEvent.type(within(dialog).getByLabelText("Full name"), "Dana Levi");
  await userEvent.type(within(dialog).getByLabelText("Email"), "dana.levi@example.com");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create user" }));

  expect(await within(dialog).findByText("This email already has an account.")).toBeTruthy();
});

test("Reset password shows the new temporary password", async () => {
  renderPage();

  await userEvent.click(
    within(await rowOf("Dana Levi")).getByRole("button", { name: "Reset password" }),
  );

  expect(api.resetPassword).toHaveBeenCalledWith(4);
  expect(await screen.findByText("Temp-Pass-123")).toBeTruthy();
});

test("Deactivate asks first; Reactivate doesn't", async () => {
  renderPage();

  await userEvent.click(
    within(await rowOf("Dana Levi")).getByRole("button", { name: "Deactivate" }),
  );
  const dialog = screen.getByRole("dialog", { name: "Deactivate Dana Levi?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Deactivate" }));
  expect(api.setUserActive).toHaveBeenCalledWith(4, false);

  await userEvent.click(
    within(await rowOf("Yoav Cohen")).getByRole("button", { name: "Reactivate" }),
  );
  expect(api.setUserActive).toHaveBeenCalledWith(5, true);
});
