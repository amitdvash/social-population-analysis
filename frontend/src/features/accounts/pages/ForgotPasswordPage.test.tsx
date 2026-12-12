import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test } from "vitest";

import { fakeApi } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { ForgotPasswordPage } from "./ForgotPasswordPage";

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/forgot-password"]}>
          <Routes>
            <Route path="forgot-password" element={<ForgotPasswordPage />} />
            <Route path="login" element={<h1>Log in</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const resetEnabled = { status: 200, body: { password_reset_enabled: true } };

async function requestLink(email: string) {
  await userEvent.type(await screen.findByLabelText("Email"), email);
  await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));
}

test("sending the email shows the same neutral confirmation", async () => {
  const requests = fakeApi({
    "GET /api/auth/options": resetEnabled,
    "POST /api/auth/forgot-password": { status: 202, body: null },
  });
  renderPage();

  await requestLink("omri.h@example.com");

  expect(await screen.findByRole("heading", { name: "Check your email" })).toBeTruthy();
  expect(screen.getByText(/If omri.h@example.com belongs to an account/)).toBeTruthy();
  expect(await requests.at(-1)?.json()).toEqual({ email: "omri.h@example.com" });
});

test("the button is off until an email is typed", async () => {
  fakeApi({ "GET /api/auth/options": resetEnabled });
  renderPage();

  expect(
    ((await screen.findByRole("button", { name: "Send reset link" })) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
});

test("too many requests says to wait and keeps the form", async () => {
  fakeApi({
    "GET /api/auth/options": resetEnabled,
    "POST /api/auth/forgot-password": { status: 429 },
  });
  renderPage();

  await requestLink("omri.h@example.com");

  expect(await screen.findByText("Too many attempts. Wait a minute and try again.")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Forgot your password?" })).toBeTruthy();
});

test("back to log in opens the login page", async () => {
  fakeApi({ "GET /api/auth/options": resetEnabled });
  renderPage();

  await userEvent.click(await screen.findByRole("link", { name: "Back to log in" }));

  expect(screen.getByRole("heading", { name: "Log in" })).toBeTruthy();
});

test("while password reset by email is off, the page says to ask the admin", async () => {
  fakeApi({ "GET /api/auth/options": { status: 200, body: { password_reset_enabled: false } } });
  renderPage();

  expect(
    await screen.findByText(
      "Password reset by email isn't set up. Ask the lab admin to reset your password.",
    ),
  ).toBeTruthy();
  expect(screen.queryByLabelText("Email")).toBeNull();
  await userEvent.click(screen.getByRole("link", { name: "Back to log in" }));
  expect(screen.getByRole("heading", { name: "Log in" })).toBeTruthy();
});
