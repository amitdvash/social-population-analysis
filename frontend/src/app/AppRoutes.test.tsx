import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";

import { theme } from "../design-system/theme";
import { AppRoutes } from "./AppRoutes";

function renderAt(path: string) {
  return render(
    <ThemeProvider theme={theme}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </ThemeProvider>,
  );
}

test("/datasets shows the Datasets page inside the shell, with its menu item current", async () => {
  renderAt("/datasets");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Datasets");
  const menu = screen.getByRole("navigation", { name: "Project" });
  expect(menu.querySelector("[aria-current=page]")?.textContent).toBe("Datasets");
});

test("the home page goes to Datasets", async () => {
  renderAt("/");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Datasets");
});

test("/kit shows the component gallery while developing", async () => {
  renderAt("/kit");

  expect(await screen.findByRole("heading", { level: 1, name: "UI kit" })).toBeTruthy();
});
