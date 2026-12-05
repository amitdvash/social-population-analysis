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

test("a page that doesn't exist says so, inside the shell, with a way back", async () => {
  renderAt("/settings");

  expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeTruthy();
  expect(screen.getByRole("navigation", { name: "Project" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Back to Datasets" }).getAttribute("href")).toBe(
    "/datasets",
  );
});

test("/datasets/upload shows the upload wizard, with Datasets still the current menu item", async () => {
  renderAt("/datasets/upload");

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Upload dataset");
  const menu = screen.getByRole("navigation", { name: "Project" });
  expect(menu.querySelector("[aria-current=page]")?.textContent).toBe("Datasets");
});
