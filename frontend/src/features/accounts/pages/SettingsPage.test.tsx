import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { aProfile, fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { ToastProvider } from "../../../design-system";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import * as api from "../api";
import { useSession } from "../session";
import { SessionProvider } from "../SessionProvider";
import { SettingsPage } from "./SettingsPage";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    getLlmAccount: vi.fn(),
    saveLlmKey: vi.fn(),
    removeLlmKey: vi.fn(),
  };
});

// The route guard opens Settings only after the session has loaded.
function AfterLogin({ children }: { children: React.ReactNode }) {
  return useSession().session.status === "loggedIn" ? children : null;
}

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <ToastProvider>
          <SessionProvider>
            <AfterLogin>
              <SettingsPage />
            </AfterLogin>
          </SessionProvider>
        </ToastProvider>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const loggedIn: FakeRoutes = {
  "GET /api/auth/me": { status: 200, body: aProfile({ role: "user" }) },
};

function failChangePassword(code: string, message: string) {
  fakeApi({
    ...loggedIn,
    "POST /api/auth/change-password": { status: 400, body: { code, message } },
  });
}

async function submitPassword(current: string, next: string) {
  await userEvent.click(await screen.findByRole("tab", { name: "Password" }));
  await userEvent.type(screen.getByLabelText("Current password"), current);
  await userEvent.type(screen.getByLabelText("New password"), next);
  await userEvent.type(screen.getByLabelText("Repeat the new password"), next);
  await userEvent.click(screen.getByRole("button", { name: "Change password" }));
}

beforeEach(() => {
  fakeApi(loggedIn);
  vi.mocked(api.getLlmAccount).mockResolvedValue({
    provider: "openrouter",
    masked_key: "sk-or-v1-••••3f9a",
    last_used: "last used today for run #14",
  });
  vi.mocked(api.removeLlmKey).mockReset();
});

test("the Profile tab shows the user's name, email and role", async () => {
  renderPage();

  expect(await screen.findByText("omri.h@example.com")).toBeTruthy();
  expect(screen.getByText("User")).toBeTruthy();
});

test("changing the password checks the new one and says when it's done", async () => {
  const requests = fakeApi({ ...loggedIn, "POST /api/auth/change-password": { status: 204 } });
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "Password" }));

  await userEvent.type(screen.getByLabelText("New password"), "short");
  expect(screen.getByText("Use at least 10 characters.")).toBeTruthy();
  await userEvent.clear(screen.getByLabelText("New password"));
  await submitPassword("old-password", "a-long-new-password");

  expect(await screen.findByText("Your password is changed.")).toBeTruthy();
  expect(await requests.at(-1)?.json()).toEqual({
    current_password: "old-password",
    new_password: "a-long-new-password",
  });
});

test("a new password with non-English characters is flagged while typing and cannot be submitted", async () => {
  const requests = fakeApi({ ...loggedIn, "POST /api/auth/change-password": { status: 204 } });
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "Password" }));

  await userEvent.type(screen.getByLabelText("Current password"), "old-password");
  await userEvent.type(screen.getByLabelText("New password"), "סיסמה-ארוכה-בעברית");
  await userEvent.type(screen.getByLabelText("Repeat the new password"), "סיסמה-ארוכה-בעברית");

  expect(
    screen.getByText(
      "Use English letters, numbers and symbols only. Check that your keyboard is set to English.",
    ),
  ).toBeTruthy();
  const button = screen.getByRole("button", { name: "Change password" });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(0);
});

test("a wrong current password shows the API's message", async () => {
  failChangePassword("wrong_password", "The current password is incorrect.");
  renderPage();

  await submitPassword("wrong-password", "a-long-new-password");

  expect(await screen.findByText("The current password is incorrect.")).toBeTruthy();
});

test("a new password the API rejects shows the API's reason", async () => {
  failChangePassword("invalid_password", "The password must not contain your email.");
  renderPage();

  await submitPassword("old-password", "omri.h@example.com-password");

  expect(await screen.findByText("The password must not contain your email.")).toBeTruthy();
});

test("the LLM account tab shows the connected key, and Remove key asks first", async () => {
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "LLM account" }));

  expect(await screen.findByText("Connected · last used today for run #14")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Remove key" }));
  const dialog = screen.getByRole("dialog", { name: "Remove your API key?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Remove key" }));

  expect(api.removeLlmKey).toHaveBeenCalled();
  expect(screen.queryByText(/Connected/)).toBeNull();
});
