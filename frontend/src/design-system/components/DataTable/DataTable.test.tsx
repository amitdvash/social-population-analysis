import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";

import { mockScreenWidth } from "../../../shared/mockScreenWidth";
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

// A table 200 px wide: DataGrid measures its box, which jsdom doesn't lay out.
function layOutTable200PxWide() {
  for (const size of ["clientWidth", "offsetWidth"] as const) {
    vi.spyOn(HTMLElement.prototype, size, "get").mockReturnValue(200);
  }
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue(
    new DOMRect(0, 0, 200, 300),
  );
}

describe("in a table narrower than its columns", () => {
  afterEach(() => vi.restoreAllMocks());

  test("on a phone a flexible column keeps a readable width; the table scrolls sideways", () => {
    layOutTable200PxWide();
    mockScreenWidth(390);
    render(<DataTable rows={rows} columns={columns} />, { wrapper });

    // 160 px Name + 100 px Posts is wider than the table, which scrolls inside its card.
    expect(screen.getByRole("columnheader", { name: "Name" }).style.width).toBe("160px");
  });

  test("on a phone a column's smaller desktop minimum does not narrow it", () => {
    layOutTable200PxWide();
    mockScreenWidth(390);
    const narrow = columns.map((column) => (column.flex ? { ...column, minWidth: 112 } : column));
    render(<DataTable rows={rows} columns={narrow} />, { wrapper });

    expect(screen.getByRole("columnheader", { name: "Name" }).style.width).toBe("160px");
  });

  test("on a desktop a flexible column takes only the space left, as before", () => {
    layOutTable200PxWide();
    render(<DataTable rows={rows} columns={columns} />, { wrapper });

    expect(screen.getByRole("columnheader", { name: "Name" }).style.width).toBe("100px");
  });
});

test("a button in a cell keeps to the row height, not the phone touch-target minimum", () => {
  render(<DataTable rows={rows} columns={columns} />, { wrapper });

  // jsdom doesn't apply media queries, so check the rule that overrides the theme's.
  const css = Array.from(document.querySelectorAll("style"))
    .map((style) => style.textContent)
    .join("");
  expect(css).toMatch(/MuiDataGrid-cell \.MuiButton-root\{min-height:auto;?\}/);
});

const firstColumnTexts = () =>
  screen
    .getAllByRole("row")
    .slice(1)
    .map((row) => row.querySelector("[role=gridcell]")?.textContent);

describe("without serverPagination", () => {
  const many = Array.from({ length: 30 }, (_, index) => ({
    id: String(index),
    name: `Study ${String(index).padStart(2, "0")}`,
    posts: index,
  }));

  test("it pages the rows it was given and sorts them by a clicked header", async () => {
    render(<DataTable rows={many} columns={columns} />, { wrapper });

    expect(screen.getByText("1–25 of 30")).toBeTruthy();
    // Its name gains ", sorted ascending" after the first click.
    await userEvent.click(screen.getByRole("columnheader", { name: /^Name/ }));
    await userEvent.click(screen.getByRole("columnheader", { name: /^Name/ }));

    expect(firstColumnTexts()[0]).toBe("Study 29");
    await userEvent.click(screen.getByRole("button", { name: "Go to next page" }));
    expect(screen.getByRole("gridcell", { name: "Study 00" })).toBeTruthy();
  });
});

describe("with serverPagination", () => {
  const page = [
    { id: "b", name: "Study B", posts: 2 },
    { id: "a", name: "Study A", posts: 1 },
  ];

  test("the row count drives the page footer, not the rows given", () => {
    render(
      <DataTable
        rows={page}
        columns={columns}
        serverPagination={{ rowCount: 60, page: 0, onPageChange: vi.fn() }}
      />,
      { wrapper },
    );

    expect(screen.getByText("1–25 of 60")).toBeTruthy();
  });

  test("the next page button asks for page 1, which counts from 0", async () => {
    const onPageChange = vi.fn();
    render(
      <DataTable
        rows={page}
        columns={columns}
        serverPagination={{ rowCount: 60, page: 0, onPageChange }}
      />,
      { wrapper },
    );

    await userEvent.click(screen.getByRole("button", { name: "Go to next page" }));

    expect(onPageChange).toHaveBeenCalledWith(1);
  });

  test("clicking a header does not sort the page", async () => {
    render(
      <DataTable
        rows={page}
        columns={columns}
        serverPagination={{ rowCount: 60, page: 0, onPageChange: vi.fn() }}
      />,
      { wrapper },
    );

    await userEvent.click(screen.getByRole("columnheader", { name: "Name" }));

    expect(firstColumnTexts()).toEqual(["Study B", "Study A"]);
  });
});
