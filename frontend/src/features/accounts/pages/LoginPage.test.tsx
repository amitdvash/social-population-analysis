import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test } from "vitest";

import { aProfile, fakeApi, notLoggedIn } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { SessionProvider } from "../SessionProvider";
import { LoginPage } from "./LoginPage";

function renderPage(state: unknown = null) {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <SessionProvider>
          <MemoryRouter initialEntries={[{ pathname: "/login", state }]}>
            <Routes>
              <Route path="login" element={<LoginPage />} />
              <Route index element={<h1>Projects</h1>} />
              <Route path="forgot-password" element={<h1>Forgot your password?</h1>} />
            </Routes>
          </MemoryRouter>
        </SessionProvider>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

async function logInAs(email: string, password: string) {
  await userEvent.type(await screen.findByLabelText("Email"), email);
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Log in" }));
}

test("logging in sends the email and password and opens the projects list", async () => {
  const requests = fakeApi({
    "GET /api/auth/me": notLoggedIn,
    "POST /api/auth/login": { status: 200, body: aProfile() },
  });
  renderPage();

  await logInAs("omri.h@example.com", "secret");

  expect(await screen.findByRole("heading", { name: "Projects" })).toBeTruthy();
  expect(await requests.at(-1)?.json()).toEqual({
    email: "omri.h@example.com",
    password: "secret",
  });
});

test("a wrong email or password says so and stays on the page", async () => {
  fakeApi({
    "GET /api/auth/me": notLoggedIn,
    "POST /api/auth/login": {
      status: 401,
      body: { code: "invalid_credentials", message: "Incorrect email or password." },
    },
  });
  renderPage();

  await logInAs("omri.h@example.com", "wrong");

  expect(
    await screen.findByText("Email or password is wrong. Check both and try again."),
  ).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Log in" })).toBeTruthy();
  expect((screen.getByLabelText("Email") as HTMLInputElement).value).toBe("omri.h@example.com");
});

test("a server that doesn't answer says to check the connection", async () => {
  fakeApi({ "GET /api/auth/me": notLoggedIn });
  renderPage();

  await logInAs("omri.h@example.com", "secret");

  expect(
    await screen.findByText("Couldn't reach the server. Check your connection and try again."),
  ).toBeTruthy();
});

test("the forgot password link opens the reset request page", async () => {
  fakeApi({ "GET /api/auth/me": notLoggedIn });
  renderPage();

  await userEvent.click(await screen.findByRole("link", { name: "Forgot your password?" }));

  expect(screen.getByRole("heading", { name: "Forgot your password?" })).toBeTruthy();
});

test("after a password reset the page says to log in with the new password", async () => {
  fakeApi({ "GET /api/auth/me": notLoggedIn });
  renderPage({ passwordReset: true });

  expect(
    await screen.findByText("Your password is changed. Log in with the new one."),
  ).toBeTruthy();
});
