import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import * as api from "../api";
import { SettingsPage } from "./SettingsPage";

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    getCurrentUser: vi.fn(),
    changePassword: vi.fn(),
    getLlmAccount: vi.fn(),
    saveLlmKey: vi.fn(),
    removeLlmKey: vi.fn(),
  };
});

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <SettingsPage />
    </ThemeProvider>,
  );
}

beforeEach(() => {
  vi.mocked(api.getCurrentUser).mockResolvedValue({
    id: 2,
    email: "omri.h@example.com",
    full_name: "Omri Hershkovich",
    role: "user",
    must_change_password: false,
  });
  vi.mocked(api.changePassword).mockReset();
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
  renderPage();
  await userEvent.click(screen.getByRole("tab", { name: "Password" }));

  await userEvent.type(screen.getByLabelText("Current password"), "old-password");
  await userEvent.type(screen.getByLabelText("New password"), "short");
  expect(screen.getByText("Use at least 10 characters.")).toBeTruthy();
  await userEvent.clear(screen.getByLabelText("New password"));
  await userEvent.type(screen.getByLabelText("New password"), "a-long-new-password");
  await userEvent.type(screen.getByLabelText("Repeat the new password"), "a-long-new-password");
  await userEvent.click(screen.getByRole("button", { name: "Change password" }));

  expect(api.changePassword).toHaveBeenCalledWith("old-password", "a-long-new-password");
  expect(await screen.findByText("Your password is changed.")).toBeTruthy();
});

test("a wrong current password says so", async () => {
  vi.mocked(api.changePassword).mockRejectedValue(new Error("400"));
  renderPage();
  await userEvent.click(screen.getByRole("tab", { name: "Password" }));

  await userEvent.type(screen.getByLabelText("Current password"), "wrong-password");
  await userEvent.type(screen.getByLabelText("New password"), "a-long-new-password");
  await userEvent.type(screen.getByLabelText("Repeat the new password"), "a-long-new-password");
  await userEvent.click(screen.getByRole("button", { name: "Change password" }));

  expect(
    await screen.findByText("The current password is wrong. Check it and try again."),
  ).toBeTruthy();
});

test("the LLM account tab shows the connected key, and Remove key asks first", async () => {
  renderPage();
  await userEvent.click(screen.getByRole("tab", { name: "LLM account" }));

  expect(await screen.findByText("Connected · last used today for run #14")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Remove key" }));
  const dialog = screen.getByRole("dialog", { name: "Remove your API key?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Remove key" }));

  expect(api.removeLlmKey).toHaveBeenCalled();
  expect(screen.queryByText(/Connected/)).toBeNull();
});
