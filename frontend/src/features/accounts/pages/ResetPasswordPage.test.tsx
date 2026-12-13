import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { expect, test } from "vitest";

import { fakeApi } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { ResetPasswordPage } from "./ResetPasswordPage";

const NEW_PASSWORD = "a brand new passphrase";

function LoginStub() {
  const location = useLocation();
  return <h1>Log in {JSON.stringify(location.state)}</h1>;
}

function AddressBar() {
  const location = useLocation();
  return (
    <output aria-label="address">{location.pathname + location.search + location.hash}</output>
  );
}

function renderPage(path = "/reset-password#token=abc123") {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="reset-password" element={<ResetPasswordPage />} />
          <Route path="login" element={<LoginStub />} />
          <Route path="forgot-password" element={<h1>Forgot your password?</h1>} />
        </Routes>
        <AddressBar />
      </MemoryRouter>
    </ThemeProvider>,
  );
}

async function choosePassword(password: string, repeat = password) {
  await userEvent.type(screen.getByLabelText("New password"), password);
  await userEvent.type(screen.getByLabelText("Repeat the new password"), repeat);
  await userEvent.click(screen.getByRole("button", { name: "Set new password" }));
}

test("a new password is sent with the token, then the login page says it changed", async () => {
  const requests = fakeApi({ "POST /api/auth/reset-password": { status: 204 } });
  renderPage();

  await choosePassword(NEW_PASSWORD);

  expect(
    await screen.findByRole("heading", { name: 'Log in {"passwordReset":true}' }),
  ).toBeTruthy();
  expect(await requests.at(-1)?.json()).toEqual({ token: "abc123", new_password: NEW_PASSWORD });
});

test("the token is read from the link and removed from the address bar", async () => {
  renderPage();

  expect(await screen.findByLabelText("address")).toHaveProperty("textContent", "/reset-password");
  expect(screen.getByRole("heading", { name: "Choose a new password" })).toBeTruthy();
});

test("an invalid or expired link offers to request a new one", async () => {
  fakeApi({
    "POST /api/auth/reset-password": {
      status: 400,
      body: { code: "invalid_reset_link", message: "Invalid or expired link." },
    },
  });
  renderPage();

  await choosePassword(NEW_PASSWORD);

  expect(await screen.findByRole("heading", { name: "This link doesn't work" })).toBeTruthy();
  await userEvent.click(screen.getByRole("link", { name: "Request a new link" }));
  expect(screen.getByRole("heading", { name: "Forgot your password?" })).toBeTruthy();
});

test("a link without a token says it doesn't work", () => {
  renderPage("/reset-password#nothing=here");

  expect(screen.getByRole("heading", { name: "This link doesn't work" })).toBeTruthy();
});

test("a password the server refuses shows its reason under the field", async () => {
  fakeApi({
    "POST /api/auth/reset-password": {
      status: 400,
      body: { code: "invalid_password", message: "The password must differ from the email." },
    },
  });
  renderPage();

  await choosePassword(NEW_PASSWORD);

  expect(await screen.findByText("The password must differ from the email.")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Choose a new password" })).toBeTruthy();
});

test("passwords that don't match keep the button off", async () => {
  renderPage();

  await userEvent.type(screen.getByLabelText("New password"), NEW_PASSWORD);
  await userEvent.type(screen.getByLabelText("Repeat the new password"), "something else");

  expect(screen.getByText("The two passwords don't match.")).toBeTruthy();
  expect(
    (screen.getByRole("button", { name: "Set new password" }) as HTMLButtonElement).disabled,
  ).toBe(true);
});
