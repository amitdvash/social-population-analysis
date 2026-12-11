import { ThemeProvider } from "@mui/material/styles";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { expect, test } from "vitest";

import { aProfile, fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { UserAccount } from "../api";
import { useSession } from "../session";
import { SessionProvider } from "../SessionProvider";
import { UsersPage } from "./UsersPage";

const dana: UserAccount = {
  id: 4,
  full_name: "Dana Levi",
  email: "dana.levi@example.com",
  role: "user",
  is_active: true,
  must_change_password: false,
  created_at: "2026-10-12T09:00:00Z",
  last_login_at: "2026-12-02T10:00:00Z",
};
// The signed-in admin (id 3 in aProfile below).
const amit: UserAccount = {
  ...dana,
  id: 3,
  full_name: "Amit Dvash",
  email: "amit.d@example.com",
  role: "admin",
};
const yoav: UserAccount = {
  ...dana,
  id: 5,
  full_name: "Yoav Cohen",
  email: "yoav.c@example.com",
  is_active: false,
};

function page(items: UserAccount[]) {
  return { status: 200, body: { items, total: items.length, page: 1, page_size: 100 } };
}

// The page reads the signed-in user, so it renders once the session has loaded.
function WhenLoggedIn({ children }: { children: ReactNode }) {
  return useSession().session.status === "loggedIn" ? children : null;
}

function renderPage(routes: FakeRoutes = {}) {
  const requests = fakeApi({
    "GET /api/auth/me": { status: 200, body: aProfile({ id: 3, role: "admin" }) },
    "GET /api/admin/users": (request) =>
      new URL(request.url).searchParams.get("include_inactive") === "true"
        ? page([dana, amit, yoav])
        : page([dana, amit]),
    ...routes,
  });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <SessionProvider>
          <WhenLoggedIn>
            <UsersPage />
          </WhenLoggedIn>
        </SessionProvider>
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

const bodyOf = (requests: Request[], method: string, pathname: string) => {
  const request = requests.find(
    (candidate) => candidate.method === method && new URL(candidate.url).pathname === pathname,
  );
  return request?.clone().json();
};

async function fillCreateForm(name: string, email: string) {
  await userEvent.click(await screen.findByRole("button", { name: "Create user" }));
  const dialog = await screen.findByRole("dialog", { name: "Create user" });
  await userEvent.type(within(dialog).getByLabelText("Full name"), name);
  await userEvent.type(within(dialog).getByLabelText("Email"), email);
  await userEvent.click(within(dialog).getByRole("button", { name: "Create user" }));
  return dialog;
}

test("lists the active users with their role, status and last login", async () => {
  renderPage();

  const danaRow = await rowOf("Dana Levi");
  expect(within(danaRow).getByText("dana.levi@example.com")).toBeTruthy();
  expect(within(danaRow).getByText("User")).toBeTruthy();
  expect(within(danaRow).getByText("Active")).toBeTruthy();
  expect(within(await rowOf("Amit Dvash")).getByText("Admin")).toBeTruthy();
  expect(screen.queryByText("Yoav Cohen")).toBeNull();
});

test("Show deactivated users asks the API for them and offers Reactivate", async () => {
  const requests = renderPage({
    "PATCH /api/admin/users/5": { status: 200, body: { ...yoav, is_active: true } },
  });
  await rowOf("Dana Levi");

  await userEvent.click(screen.getByLabelText("Show deactivated users"));

  const yoavRow = await rowOf("Yoav Cohen");
  expect(within(yoavRow).getByText("Deactivated")).toBeTruthy();
  expect(
    requests.some(
      (request) => new URL(request.url).searchParams.get("include_inactive") === "true",
    ),
  ).toBe(true);

  await userEvent.click(within(yoavRow).getByRole("button", { name: "Reactivate" }));
  await waitFor(async () =>
    expect(await bodyOf(requests, "PATCH", "/api/admin/users/5")).toEqual({ is_active: true }),
  );
});

test("Create user sends a generated temporary password and shows it once", async () => {
  const requests = renderPage({
    "POST /api/admin/users": {
      status: 201,
      body: { ...dana, id: 9, full_name: "Tamar Tsur", email: "tamar.t@example.com" },
    },
  });
  await rowOf("Dana Levi");

  await fillCreateForm("Tamar Tsur", "tamar.t@example.com");

  const shown = await screen.findByRole("dialog", { name: "Temporary password" });
  const sent = await bodyOf(requests, "POST", "/api/admin/users");
  expect(sent).toMatchObject({
    email: "tamar.t@example.com",
    full_name: "Tamar Tsur",
    role: "user",
  });
  expect(sent.temporary_password).toMatch(/^[A-Za-z0-9]{14,}$/);
  expect(within(shown).getByText(sent.temporary_password)).toBeTruthy();
  expect(within(shown).getByText(/Send this password to Tamar Tsur/)).toBeTruthy();
});

test("an email that already has an account is flagged on the email field", async () => {
  renderPage({ "POST /api/admin/users": apiError(409, "email_taken") });
  await rowOf("Dana Levi");

  const dialog = await fillCreateForm("Dana Levi", "dana.levi@example.com");

  expect(await within(dialog).findByText(/Another user already has this email/)).toBeTruthy();
  expect(screen.queryByRole("dialog", { name: "Temporary password" })).toBeNull();
});

test("a rejected field shows the server's message in the dialog", async () => {
  renderPage({ "POST /api/admin/users": apiError(400, "invalid_field") });
  await rowOf("Dana Levi");

  const dialog = await fillCreateForm("Tamar Tsur", "tamar.t@example.com");

  expect(await within(dialog).findByText("Server wording.")).toBeTruthy();
});

test("any other create error shows a general message in the dialog", async () => {
  renderPage({ "POST /api/admin/users": apiError(500, "internal_error") });
  await rowOf("Dana Levi");

  const dialog = await fillCreateForm("Tamar Tsur", "tamar.t@example.com");

  expect(await within(dialog).findByText(/Something went wrong/)).toBeTruthy();
});

test("Edit starts with the user's values and sends only what changed", async () => {
  const requests = renderPage({
    "PATCH /api/admin/users/4": { status: 200, body: { ...dana, full_name: "Dana Levi-Cohen" } },
  });

  await userEvent.click(within(await rowOf("Dana Levi")).getByRole("button", { name: "Edit" }));
  const dialog = await screen.findByRole("dialog", { name: "Edit user" });
  expect((within(dialog).getByLabelText("Email") as HTMLInputElement).value).toBe(dana.email);
  expect(within(dialog).getByRole("button", { name: "Save changes" })).toHaveProperty(
    "disabled",
    true,
  );
  await userEvent.type(within(dialog).getByLabelText("Full name"), "-Cohen");
  await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

  await waitFor(async () =>
    expect(await bodyOf(requests, "PATCH", "/api/admin/users/4")).toEqual({
      full_name: "Dana Levi-Cohen",
    }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit user" })).toBeNull());
});

test("Edit flags a taken email on the email field", async () => {
  renderPage({ "PATCH /api/admin/users/4": apiError(409, "email_taken") });

  await userEvent.click(within(await rowOf("Dana Levi")).getByRole("button", { name: "Edit" }));
  const dialog = await screen.findByRole("dialog", { name: "Edit user" });
  await userEvent.clear(within(dialog).getByLabelText("Email"));
  await userEvent.type(within(dialog).getByLabelText("Email"), "amit.d@example.com");
  await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

  expect(await within(dialog).findByText(/Another user already has this email/)).toBeTruthy();
});

test("Edit explains the last active admin error", async () => {
  renderPage({ "PATCH /api/admin/users/4": apiError(400, "last_active_admin") });

  await userEvent.click(within(await rowOf("Dana Levi")).getByRole("button", { name: "Edit" }));
  const dialog = await screen.findByRole("dialog", { name: "Edit user" });
  await userEvent.click(within(dialog).getByRole("combobox", { name: /Role/ }));
  await userEvent.click(await screen.findByRole("option", { name: "Admin" }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

  expect(await within(dialog).findByText(/at least one active admin/)).toBeTruthy();
});

test("you can't change your own role or deactivate yourself", async () => {
  renderPage();

  const myRow = await rowOf("Amit Dvash");
  expect(within(myRow).queryByRole("button", { name: "Deactivate" })).toBeNull();
  expect(within(await rowOf("Dana Levi")).getByRole("button", { name: "Deactivate" })).toBeTruthy();

  await userEvent.click(within(myRow).getByRole("button", { name: "Edit" }));
  const dialog = await screen.findByRole("dialog", { name: "Edit user" });
  expect(within(dialog).getByRole("combobox", { name: /Role/ }).getAttribute("aria-disabled")).toBe(
    "true",
  );
});

test("Deactivate asks first, then sends is_active false", async () => {
  const requests = renderPage({
    "PATCH /api/admin/users/4": { status: 200, body: { ...dana, is_active: false } },
  });

  await userEvent.click(
    within(await rowOf("Dana Levi")).getByRole("button", { name: "Deactivate" }),
  );
  expect(requests.some((request) => request.method === "PATCH")).toBe(false);
  const dialog = screen.getByRole("dialog", { name: "Deactivate Dana Levi?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Deactivate" }));

  await waitFor(async () =>
    expect(await bodyOf(requests, "PATCH", "/api/admin/users/4")).toEqual({ is_active: false }),
  );
});

test("a refused deactivation shows its reason in the dialog", async () => {
  renderPage({ "PATCH /api/admin/users/4": apiError(400, "last_active_admin") });

  await userEvent.click(
    within(await rowOf("Dana Levi")).getByRole("button", { name: "Deactivate" }),
  );
  const dialog = screen.getByRole("dialog", { name: "Deactivate Dana Levi?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Deactivate" }));

  expect(await within(dialog).findByText(/at least one active admin/)).toBeTruthy();
});

test("Reset password asks first, then shows the new temporary password once", async () => {
  const requests = renderPage({ "POST /api/admin/users/4/reset-password": { status: 204 } });

  await userEvent.click(
    within(await rowOf("Dana Levi")).getByRole("button", { name: "Reset password" }),
  );
  const confirm = screen.getByRole("dialog", { name: "Reset password for Dana Levi?" });
  expect(within(confirm).getByText(/current password stops working/)).toBeTruthy();
  expect(requests.some((request) => request.method === "POST")).toBe(false);
  await userEvent.click(within(confirm).getByRole("button", { name: "Reset password" }));

  const shown = await screen.findByRole("dialog", { name: "Temporary password" });
  const sent = await bodyOf(requests, "POST", "/api/admin/users/4/reset-password");
  expect(within(shown).getByText(sent.temporary_password)).toBeTruthy();
});

test("a failed reactivation is shown on the page", async () => {
  renderPage({ "PATCH /api/admin/users/5": apiError(500, "internal_error") });
  await rowOf("Dana Levi");
  await userEvent.click(screen.getByLabelText("Show deactivated users"));

  await userEvent.click(
    within(await rowOf("Yoav Cohen")).getByRole("button", { name: "Reactivate" }),
  );

  expect(await screen.findByText(/Yoav Cohen wasn't reactivated/)).toBeTruthy();
});

test("a failed reset is shown in its dialog", async () => {
  renderPage({ "POST /api/admin/users/4/reset-password": apiError(500, "internal_error") });

  await userEvent.click(
    within(await rowOf("Dana Levi")).getByRole("button", { name: "Reset password" }),
  );
  const confirm = screen.getByRole("dialog", { name: "Reset password for Dana Levi?" });
  await userEvent.click(within(confirm).getByRole("button", { name: "Reset password" }));

  expect(await within(confirm).findByText(/Something went wrong/)).toBeTruthy();
});
