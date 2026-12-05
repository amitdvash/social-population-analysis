import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { logIn, type Profile } from "../api";
import { LoginPage } from "./LoginPage";

vi.mock("../api");

const profile: Profile = {
  id: 2,
  email: "omri.h@example.com",
  full_name: "Omri Hershkovich",
  role: "user",
  must_change_password: false,
};

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="login" element={<LoginPage />} />
          <Route index element={<h1>Projects</h1>} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  );
}

async function logInAs(email: string, password: string) {
  await userEvent.type(screen.getByLabelText("Email"), email);
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Log in" }));
}

beforeEach(() => {
  vi.mocked(logIn).mockReset();
});

test("logging in sends the email and password and opens the projects list", async () => {
  vi.mocked(logIn).mockResolvedValue(profile);
  renderPage();

  await logInAs("omri.h@example.com", "secret");

  expect(logIn).toHaveBeenCalledWith("omri.h@example.com", "secret");
  expect(await screen.findByRole("heading", { name: "Projects" })).toBeTruthy();
});

test("a wrong email or password says so and stays on the page", async () => {
  vi.mocked(logIn).mockRejectedValue(new Error("401"));
  renderPage();

  await logInAs("omri.h@example.com", "wrong");

  expect(
    await screen.findByText("Email or password is wrong. Check both and try again."),
  ).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Log in" })).toBeTruthy();
});
