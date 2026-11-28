import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { DataTable } from "./DataTable";

const columns = [
  { field: "name", headerName: "Name", flex: 1 },
  { field: "posts", headerName: "Posts", type: "number" as const },
];
const rows = [
  { id: "a", name: "Depression study", posts: 120 },
  { id: "b", name: "Anxiety study", posts: 80 },
];

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <ThemeProvider theme={theme}>{children}</ThemeProvider>
);

test("shows the column headers and the rows", () => {
  render(<DataTable rows={rows} columns={columns} />, { wrapper });

  expect(screen.getByRole("columnheader", { name: "Name" })).toBeTruthy();
  expect(screen.getByRole("columnheader", { name: "Posts" })).toBeTruthy();
  expect(screen.getByRole("gridcell", { name: "Depression study" })).toBeTruthy();
  expect(screen.getByRole("gridcell", { name: "Anxiety study" })).toBeTruthy();
});

test("clicking a row reports which row", async () => {
  const onRowClick = vi.fn();
  render(<DataTable rows={rows} columns={columns} onRowClick={onRowClick} />, { wrapper });

  await userEvent.click(screen.getByRole("gridcell", { name: "Anxiety study" }));

  expect(onRowClick.mock.calls[0][0].row.name).toBe("Anxiety study");
});

test("pages hold 25 rows, so a 30-row list shows the first 25", () => {
  const many = Array.from({ length: 30 }, (_, index) => ({
    id: String(index),
    name: `Study ${index}`,
    posts: index,
  }));
  render(<DataTable rows={many} columns={columns} />, { wrapper });

  expect(screen.getByRole("gridcell", { name: "Study 24" })).toBeTruthy();
  expect(screen.queryByRole("gridcell", { name: "Study 25" })).toBeNull();
});

test("clicking a row doesn't leave it selected", async () => {
  render(<DataTable rows={rows} columns={columns} onRowClick={vi.fn()} />, { wrapper });

  await userEvent.click(screen.getByRole("gridcell", { name: "Anxiety study" }));

  const row = screen.getByRole("gridcell", { name: "Anxiety study" }).closest("[role=row]");
  expect(row?.getAttribute("aria-selected")).not.toBe("true");
});

test("a cell moved to with the keyboard gets a visible focus ring", () => {
  render(<DataTable rows={rows} columns={columns} />, { wrapper });

  // jsdom can't apply :focus-visible, so check the rule the table ships with.
  const css = Array.from(document.querySelectorAll("style"))
    .map((style) => style.textContent)
    .join("");
  expect(css).toMatch(/MuiDataGrid-cell:focus-visible[^{]*\{[^}]*outline:\s*2px solid/);
  expect(css).toMatch(/MuiDataGrid-columnHeader:focus-visible[^{]*\{[^}]*outline:\s*2px solid/);
});
